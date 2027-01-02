/*
 * scripts/_n56_apt_http.c
 * Native BearSSL HTTP/HTTPS APT acquisition method for iOS 6.1.4 on iPhone 6 Plus (N56AP).
 *
 * Replaces apt7-lib's 2016 CFNetwork-based /usr/lib/apt/methods/http (& https symlink), which:
 *   - Uses iOS 6 SecureTransport (TLS 1.0 only -> fails/hangs on modern HTTPS repos & redirects)
 *   - Defaults to HTTP pipelining & persistent CFReadStreams that stall indefinitely on CDNs
 *   - Can hang forever on IPv6 blackholes or dead legacy repositories
 *
 * Features:
 *   - Full APT 0.7 / Cydia 1.1.30 method protocol (100/102/200/201/400, 600/601)
 *   - Modern TLS 1.2 + SNI via BearSSL with /usr/share/skeuse/cacert.pem trust anchors
 *   - Verified-first TLS with automatic legacy-cert fallback (for expired iOS 6 repo certs)
 *   - IPv4-first dialing + strict poll() connect & I/O timeouts (impossible to hang 30+ min)
 *   - Connection: close & Pipeline disabled (zero keep-alive / pipelining stalls)
 *   - Seamless HTTP <-> HTTPS redirects (up to 8 hops) & 304 Not Modified (IMS-Hit)
 *   - Unlimited streaming directly to disk + simultaneous MD5 / SHA1 / SHA256 calculation
 *   - Self-test CLI: n56_apt_http --test <url> [out_file]
 *
 * Compiles cleanly both as arm64 iOS 10 (/usr/lib/dyld64, libSystem only) and Linux x86_64.
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <poll.h>
#include <time.h>
#include <netdb.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include "bearssl.h"

#ifndef CA_PATH
#define CA_PATH "/usr/share/skeuse/cacert.pem"
#endif

#define MAX_URL       2048
#define MAX_HDR       32768
#define MAX_REDIR     8
#define IO_CHUNK      16384
#define DEFAULT_TO_S  15

/* ---------------------------------------------------------------- helpers */
static void safe_cpy(char *dst, size_t cap, const char *src) {
    if (!cap) return;
    if (!src) { dst[0] = 0; return; }
    size_t n = strlen(src);
    if (n >= cap) n = cap - 1;
    memcpy(dst, src, n);
    dst[n] = 0;
}

static int has_prefix_ci(const char *s, const char *p) {
    for (; *p; s++, p++) {
        char a = *s, b = *p;
        if (a >= 'A' && a <= 'Z') a += 32;
        if (b >= 'A' && b <= 'Z') b += 32;
        if (a != b) return 0;
    }
    return 1;
}

static int has_substr_ci(const char *hay, const char *needle) {
    size_t nl = strlen(needle);
    if (!nl) return 1;
    for (; *hay; hay++) {
        if (has_prefix_ci(hay, needle)) return 1;
    }
    return 0;
}

static void trim_crlf(char *s) {
    size_t n = strlen(s);
    while (n > 0 && (s[n - 1] == '\r' || s[n - 1] == '\n' || s[n - 1] == ' ' || s[n - 1] == '\t'))
        s[--n] = 0;
}

static const char *skip_ws(const char *s) {
    while (*s == ' ' || *s == '\t') s++;
    return s;
}

static void to_hex(const unsigned char *in, size_t n, char *out) {
    static const char hx[] = "0123456789abcdef";
    for (size_t i = 0; i < n; i++) {
        out[i * 2]     = hx[in[i] >> 4];
        out[i * 2 + 1] = hx[in[i] & 0x0f];
    }
    out[n * 2] = 0;
}

/* ---------------------------------------------------------------- URL parsing */
struct purl {
    int  is_https;
    char host[256];
    char port[8];
    char path[MAX_URL + 2];
};

static int parse_url(const char *u, struct purl *o) {
    memset(o, 0, sizeof *o);
    size_t n = strlen(u);
    if (n < 8 || n > MAX_URL) return 0;
    const char *h = NULL;
    if (has_prefix_ci(u, "https://")) {
        o->is_https = 1;
        h = u + 8;
        safe_cpy(o->port, sizeof o->port, "443");
    } else if (has_prefix_ci(u, "http://")) {
        o->is_https = 0;
        h = u + 7;
        safe_cpy(o->port, sizeof o->port, "80");
    } else {
        return 0;
    }

    const char *e = h;
    while (*e && *e != '/' && *e != '?' && *e != '#') e++;

    /* Strip optional userinfo@ if present */
    const char *at = memchr(h, '@', (size_t)(e - h));
    if (at) h = at + 1;

    if (h >= e) return 0;
    if (*h == '[') {
        /* IPv6 literal [::1]:port */
        const char *rb = memchr(h + 1, ']', (size_t)(e - h - 1));
        if (!rb) return 0;
        size_t hl = (size_t)(rb - (h + 1));
        if (hl == 0 || hl >= sizeof o->host) return 0;
        memcpy(o->host, h + 1, hl);
        o->host[hl] = 0;
        if (rb + 1 < e) {
            if (rb[1] != ':') return 0;
            size_t pl = (size_t)(e - (rb + 2));
            if (pl == 0 || pl > 5) return 0;
            memcpy(o->port, rb + 2, pl);
            o->port[pl] = 0;
        }
    } else {
        size_t hl = 0;
        while (h + hl < e && h[hl] != ':') hl++;
        if (hl == 0 || hl >= sizeof o->host) return 0;
        for (size_t i = 0; i < hl; i++) {
            char c = h[i];
            o->host[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
        }
        o->host[hl] = 0;
        if (h + hl < e && h[hl] == ':') {
            size_t pl = (size_t)(e - (h + hl + 1));
            if (pl == 0 || pl > 5) return 0;
            for (size_t i = 0; i < pl; i++) {
                char c = h[hl + 1 + i];
                if (c < '0' || c > '9') return 0;
                o->port[i] = c;
            }
            o->port[pl] = 0;
            int pv = atoi(o->port);
            if (pv < 1 || pv > 65535) return 0;
        }
    }

    size_t k = 0;
    const char *rest = e;
    if (*rest != '/') o->path[k++] = '/';
    for (; *rest && *rest != '#' && k < MAX_URL; rest++) {
        if (*rest == ' ') {
            if (k + 3 >= MAX_URL) break;
            o->path[k++] = '%'; o->path[k++] = '2'; o->path[k++] = '0';
        } else {
            o->path[k++] = *rest;
        }
    }
    o->path[k] = 0;
    return 1;
}

static void resolve_redirect(const struct purl *base, const char *loc, char *out, size_t cap) {
    if (has_prefix_ci(loc, "http://") || has_prefix_ci(loc, "https://")) {
        safe_cpy(out, cap, loc);
        return;
    }
    const char *scheme = base->is_https ? "https" : "http";
    if (loc[0] == '/' && loc[1] == '/') {
        snprintf(out, cap, "%s:%s", scheme, loc);
        return;
    }
    int def_port = (base->is_https && !strcmp(base->port, "443")) ||
                   (!base->is_https && !strcmp(base->port, "80"));
    if (loc[0] == '/') {
        snprintf(out, cap, "%s://%s%s%s%s",
                 scheme, base->host, def_port ? "" : ":", def_port ? "" : base->port, loc);
        return;
    }
    /* Relative to current directory */
    char dir[MAX_URL + 2];
    safe_cpy(dir, sizeof dir, base->path);
    char *q = strchr(dir, '?');
    if (q) *q = 0;
    char *sl = strrchr(dir, '/');
    if (sl) sl[1] = 0;
    else safe_cpy(dir, sizeof dir, "/");
    snprintf(out, cap, "%s://%s%s%s%s%s",
             scheme, base->host, def_port ? "" : ":", def_port ? "" : base->port, dir, loc);
}

/* ---------------------------------------------------------------- BearSSL trust anchors */
static br_x509_trust_anchor *g_ta = NULL;
static size_t g_ta_n = 0;
static int g_ta_loaded = 0;

typedef struct { uint8_t *p; size_t n, cap; } vec_t;
static int vec_add(vec_t *v, const void *d, size_t n) {
    if (v->n + n > v->cap) {
        size_t nc = v->cap ? v->cap * 2 : 512;
        while (nc < v->n + n) nc *= 2;
        uint8_t *np = realloc(v->p, nc);
        if (!np) return -1;
        v->p = np; v->cap = nc;
    }
    memcpy(v->p + v->n, d, n);
    v->n += n;
    return 0;
}
static void dn_append(void *ctx, const void *buf, size_t len) { (void)vec_add((vec_t *)ctx, buf, len); }

static int b64v(int c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static int add_anchor(const uint8_t *der, size_t len) {
    br_x509_decoder_context dc;
    vec_t dn = { 0, 0, 0 };
    br_x509_decoder_init(&dc, dn_append, &dn);
    br_x509_decoder_push(&dc, der, len);
    const br_x509_pkey *pk = br_x509_decoder_get_pkey(&dc);
    if (br_x509_decoder_last_error(&dc) != 0 || !pk || !br_x509_decoder_isCA(&dc)) {
        free(dn.p); return 0;
    }
    br_x509_trust_anchor *t = realloc(g_ta, (g_ta_n + 1) * sizeof *g_ta);
    if (!t) { free(dn.p); return 0; }
    g_ta = t;
    br_x509_trust_anchor *a = &g_ta[g_ta_n];
    memset(a, 0, sizeof *a);
    a->dn.data = dn.p;
    a->dn.len = dn.n;
    a->flags = BR_X509_TA_CA;
    a->pkey.key_type = pk->key_type;
    if (pk->key_type == BR_KEYTYPE_RSA) {
        a->pkey.key.rsa.n = malloc(pk->key.rsa.nlen);
        a->pkey.key.rsa.e = malloc(pk->key.rsa.elen);
        if (!a->pkey.key.rsa.n || !a->pkey.key.rsa.e) return 0;
        memcpy(a->pkey.key.rsa.n, pk->key.rsa.n, pk->key.rsa.nlen);
        a->pkey.key.rsa.nlen = pk->key.rsa.nlen;
        memcpy(a->pkey.key.rsa.e, pk->key.rsa.e, pk->key.rsa.elen);
        a->pkey.key.rsa.elen = pk->key.rsa.elen;
    } else if (pk->key_type == BR_KEYTYPE_EC) {
        a->pkey.key.ec.curve = pk->key.ec.curve;
        a->pkey.key.ec.q = malloc(pk->key.ec.qlen);
        if (!a->pkey.key.ec.q) return 0;
        memcpy(a->pkey.key.ec.q, pk->key.ec.q, pk->key.ec.qlen);
        a->pkey.key.ec.qlen = pk->key.ec.qlen;
    } else {
        free(dn.p); return 0;
    }
    g_ta_n++;
    return 1;
}

static void load_anchors_once(void) {
    if (g_ta_loaded) return;
    g_ta_loaded = 1;
    static const char *paths[] = {
        CA_PATH,
        "/private/etc/ssl/certs/cacert.pem",
        "/etc/ssl/certs/cacert.pem",
        "/etc/ssl/certs/ca-certificates.crt",
        NULL
    };
    FILE *f = NULL;
    for (int i = 0; paths[i]; i++) {
        f = fopen(paths[i], "r");
        if (f) break;
    }
    if (!f) return;
    char line[256];
    vec_t der = { 0, 0, 0 };
    int in = 0;
    unsigned acc = 0;
    int bits = 0;
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, "-----BEGIN CERTIFICATE", 22)) {
            in = 1; der.n = 0; acc = 0; bits = 0; continue;
        }
        if (!strncmp(line, "-----END CERTIFICATE", 20)) {
            if (in && der.n) add_anchor(der.p, der.n);
            in = 0; continue;
        }
        if (!in || line[0] == '#') continue;
        for (char *p = line; *p; p++) {
            int v = b64v((unsigned char)*p);
            if (v < 0) continue;
            acc = (acc << 6) | (unsigned)v;
            bits += 6;
            if (bits >= 8) {
                bits -= 8;
                uint8_t b = (uint8_t)(acc >> bits);
                acc &= (1u << bits) - 1;
                if (vec_add(&der, &b, 1)) { in = 0; break; }
            }
        }
    }
    free(der.p);
    fclose(f);
}

/* ---------------------------------------------------------------- BearSSL fallback X.509 (extracts leaf pubkey only) */
typedef struct {
    const br_x509_class *vtable;
    br_x509_decoder_context dc;
    int got_leaf;
    int in_leaf;
    int err;
} n56_x509_noverify;

static void nv_start_chain(const br_x509_class **ctx, const char *server_name) {
    (void)server_name;
    n56_x509_noverify *xc = (n56_x509_noverify *)ctx;
    xc->got_leaf = 0;
    xc->in_leaf = 0;
    xc->err = 0;
}
static void nv_start_cert(const br_x509_class **ctx, uint32_t length) {
    (void)length;
    n56_x509_noverify *xc = (n56_x509_noverify *)ctx;
    if (!xc->got_leaf) {
        br_x509_decoder_init(&xc->dc, NULL, NULL);
        xc->in_leaf = 1;
    }
}
static void nv_append(const br_x509_class **ctx, const unsigned char *buf, size_t len) {
    n56_x509_noverify *xc = (n56_x509_noverify *)ctx;
    if (xc->in_leaf) br_x509_decoder_push(&xc->dc, buf, len);
}
static void nv_end_cert(const br_x509_class **ctx) {
    n56_x509_noverify *xc = (n56_x509_noverify *)ctx;
    if (xc->in_leaf) {
        xc->in_leaf = 0;
        xc->got_leaf = 1;
        xc->err = br_x509_decoder_last_error(&xc->dc);
    }
}
static unsigned nv_end_chain(const br_x509_class **ctx) {
    n56_x509_noverify *xc = (n56_x509_noverify *)ctx;
    if (!xc->got_leaf) return BR_ERR_X509_EMPTY_CHAIN;
    return (unsigned)xc->err;
}
static const br_x509_pkey *nv_get_pkey(const br_x509_class *const *ctx, unsigned *usages) {
    const n56_x509_noverify *xc = (const n56_x509_noverify *)ctx;
    if (usages) *usages = BR_KEYTYPE_KEYX | BR_KEYTYPE_SIGN;
    return br_x509_decoder_get_pkey((br_x509_decoder_context *)&xc->dc);
}

static const br_x509_class g_nv_vtable = {
    sizeof(n56_x509_noverify),
    nv_start_chain,
    nv_start_cert,
    nv_append,
    nv_end_cert,
    nv_end_chain,
    nv_get_pkey
};

/* ---------------------------------------------------------------- Transport (plain TCP or BearSSL TLS) */
struct transport {
    int fd;
    int is_tls;
    int timeout_ms;
    int timed_out;
    br_ssl_client_context *sc;
    br_x509_minimal_context *xc_min;
    n56_x509_noverify *xc_nv;
    unsigned char *iobuf;
    br_sslio_context *ioc;
};

static int raw_read_cb(void *ctx, unsigned char *buf, size_t len) {
    struct transport *t = (struct transport *)ctx;
    for (;;) {
        struct pollfd p = { t->fd, POLLIN, 0 };
        int r = poll(&p, 1, t->timeout_ms);
        if (r == 0) { t->timed_out = 1; return -1; }
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        ssize_t n = read(t->fd, buf, len);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        return n <= 0 ? -1 : (int)n;
    }
}

static int raw_write_cb(void *ctx, const unsigned char *buf, size_t len) {
    struct transport *t = (struct transport *)ctx;
    for (;;) {
        struct pollfd p = { t->fd, POLLOUT, 0 };
        int r = poll(&p, 1, t->timeout_ms);
        if (r == 0) { t->timed_out = 1; return -1; }
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        ssize_t n = write(t->fd, buf, len);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        return n <= 0 ? -1 : (int)n;
    }
}

static int tr_read(struct transport *t, unsigned char *buf, size_t len, int *clean_eof) {
    *clean_eof = 0;
    if (t->is_tls) {
        int r = br_sslio_read(t->ioc, buf, len);
        if (r < 0) {
            int e = br_ssl_engine_last_error(&t->sc->eng);
            if (e == BR_ERR_OK && !t->timed_out) *clean_eof = 1;
            return -1;
        }
        return r;
    }
    for (;;) {
        struct pollfd p = { t->fd, POLLIN, 0 };
        int r = poll(&p, 1, t->timeout_ms);
        if (r == 0) { t->timed_out = 1; return -1; }
        if (r < 0) { if (errno == EINTR) continue; return -1; }
        ssize_t n = read(t->fd, buf, len);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (n == 0) { *clean_eof = 1; return -1; }
        if (n < 0) return -1;
        return (int)n;
    }
}

static int tr_write_all(struct transport *t, const void *buf, size_t len) {
    if (t->is_tls) {
        if (br_sslio_write_all(t->ioc, buf, len) < 0) return -1;
        if (br_sslio_flush(t->ioc) < 0) return -1;
        return 0;
    }
    const unsigned char *p = (const unsigned char *)buf;
    while (len > 0) {
        int n = raw_write_cb(t, p, len);
        if (n <= 0) return -1;
        p += n;
        len -= (size_t)n;
    }
    return 0;
}

static void tr_close(struct transport *t) {
    if (t->fd >= 0) { close(t->fd); t->fd = -1; }
    free(t->ioc); t->ioc = NULL;
    free(t->iobuf); t->iobuf = NULL;
    free(t->xc_min); t->xc_min = NULL;
    free(t->xc_nv); t->xc_nv = NULL;
    free(t->sc); t->sc = NULL;
}

/* IPv4-first non-blocking dial with strict timeout */
static int dial_tcp(const struct purl *u, int timeout_ms, char *err_msg, size_t err_cap, char *fail_reason, size_t fr_cap) {
    struct addrinfo hints, *res = NULL;
    memset(&hints, 0, sizeof hints);
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_family = AF_UNSPEC;

    int gai = getaddrinfo(u->host, u->port, &hints, &res);
    if (gai != 0 || !res) {
        snprintf(err_msg, err_cap, "Could not resolve '%s'", u->host);
        safe_cpy(fail_reason, fr_cap, "TmpResolveFailure");
        return -1;
    }

    int conn_to = timeout_ms < 8000 ? timeout_ms : 8000;
    int last_err = 0;
    int saw_timeout = 0;

    /* Pass 0: AF_INET (IPv4 first), Pass 1: AF_INET6 */
    for (int pass = 0; pass < 2; pass++) {
        int want_fam = (pass == 0) ? AF_INET : AF_INET6;
        for (struct addrinfo *ai = res; ai; ai = ai->ai_next) {
            if (ai->ai_family != want_fam) continue;
            int s = socket(ai->ai_family, ai->ai_socktype, 0);
            if (s < 0) continue;
#ifdef SO_NOSIGPIPE
            int one = 1;
            setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
#endif
            int fl = fcntl(s, F_GETFL, 0);
            if (fl >= 0) fcntl(s, F_SETFL, fl | O_NONBLOCK);
            int r = connect(s, ai->ai_addr, ai->ai_addrlen);
            if (r < 0 && errno == EINPROGRESS) {
                struct pollfd p = { s, POLLOUT, 0 };
                int pr = poll(&p, 1, conn_to);
                if (pr == 1) {
                    int soe = 0;
                    socklen_t sl = sizeof soe;
                    getsockopt(s, SOL_SOCKET, SO_ERROR, &soe, &sl);
                    if (soe == 0) r = 0;
                    else { last_err = soe; r = -1; }
                } else {
                    saw_timeout = 1;
                    r = -1;
                }
            } else if (r < 0) {
                last_err = errno;
            }
            if (r == 0) {
                freeaddrinfo(res);
                return s;
            }
            close(s);
        }
    }
    freeaddrinfo(res);

    if (saw_timeout) {
        snprintf(err_msg, err_cap, "Connection timed out to %s:%s", u->host, u->port);
        safe_cpy(fail_reason, fr_cap, "Timeout");
    } else if (last_err == ECONNREFUSED) {
        snprintf(err_msg, err_cap, "Connection refused by %s:%s", u->host, u->port);
        safe_cpy(fail_reason, fr_cap, "ConnectionRefused");
    } else {
        snprintf(err_msg, err_cap, "Could not connect to %s:%s (errno=%d)", u->host, u->port, last_err);
        safe_cpy(fail_reason, fr_cap, "ConnectionRefused");
    }
    return -1;
}

static int tr_init_tls(struct transport *t, const char *host, int verify_peer) {
    t->is_tls = 1;
    t->sc = calloc(1, sizeof *t->sc);
    t->iobuf = malloc(BR_SSL_BUFSIZE_BIDI);
    t->ioc = calloc(1, sizeof *t->ioc);
    if (!t->sc || !t->iobuf || !t->ioc) return -1;

    if (verify_peer && g_ta_n > 0) {
        t->xc_min = calloc(1, sizeof *t->xc_min);
        if (!t->xc_min) return -1;
        br_ssl_client_init_full(t->sc, t->xc_min, g_ta, g_ta_n);
        time_t now = time(NULL);
        if (now > 1577836800) { /* >= 2020-01-01 */
            uint32_t days = (uint32_t)(now / 86400) + 719528u;
            uint32_t secs = (uint32_t)(now % 86400);
            br_x509_minimal_set_time(t->xc_min, days, secs);
        }
    } else {
        t->xc_min = calloc(1, sizeof *t->xc_min);
        t->xc_nv = calloc(1, sizeof *t->xc_nv);
        if (!t->xc_min || !t->xc_nv) return -1;
        br_ssl_client_init_full(t->sc, t->xc_min, NULL, 0);
        t->xc_nv->vtable = &g_nv_vtable;
        br_ssl_engine_set_x509(&t->sc->eng, &t->xc_nv->vtable);
    }

    unsigned char seed[32];
    int rf = open("/dev/urandom", O_RDONLY);
    ssize_t g = (rf >= 0) ? read(rf, seed, sizeof seed) : -1;
    if (rf >= 0) close(rf);
    if (g != (ssize_t)sizeof seed) return -1;
    br_ssl_engine_inject_entropy(&t->sc->eng, seed, sizeof seed);
    memset(seed, 0, sizeof seed);

    br_ssl_engine_set_buffer(&t->sc->eng, t->iobuf, BR_SSL_BUFSIZE_BIDI, 1);
    if (!br_ssl_client_reset(t->sc, host, 0)) return -1;
    br_sslio_init(t->ioc, &t->sc->eng, raw_read_cb, t, raw_write_cb, t);
    return 0;
}

/* ---------------------------------------------------------------- HTTP Header Parsing */
static int hdr_get(const char *h, size_t hn, const char *name, char *out, size_t cap) {
    size_t nl = strlen(name);
    for (size_t i = 0; i < hn;) {
        const char *e = memchr(h + i, '\n', hn - i);
        size_t ll = e ? (size_t)(e - (h + i)) : hn - i;
        if (ll > nl + 1 && !strncasecmp(h + i, name, nl) && h[i + nl] == ':') {
            const char *v = h + i + nl + 1;
            size_t vl = ll - nl - 1;
            while (vl && (*v == ' ' || *v == '\t')) { v++; vl--; }
            while (vl && (v[vl - 1] == '\r' || v[vl - 1] == ' ' || v[vl - 1] == '\t')) vl--;
            if (vl >= cap) vl = cap - 1;
            memcpy(out, v, vl);
            out[vl] = 0;
            return 1;
        }
        i += ll + 1;
    }
    return 0;
}

/* ---------------------------------------------------------------- APT Method Output */
static int g_test_mode = 0;
static int g_timeout_s = DEFAULT_TO_S;
static int g_strict_tls = 0;
static char g_user_agent[256] = "Telesphoreo APT-HTTP/1.0.592";
static char g_machine[64] = "iPhone7,1";

static void apt_status(const char *orig_uri, const char *msg) {
    if (g_test_mode) {
        fprintf(stderr, "[STATUS] %s: %s\n", orig_uri, msg);
        return;
    }
    printf("102 Status\nURI: %s\nMessage: %s\n\n", orig_uri, msg);
    fflush(stdout);
}

static void apt_uri_start(const char *orig_uri, int has_size, uint64_t size, const char *last_mod) {
    if (g_test_mode) {
        fprintf(stderr, "[START] %s size=%llu lm=%s\n",
                orig_uri, (unsigned long long)size, last_mod[0] ? last_mod : "-");
        return;
    }
    printf("200 URI Start\nURI: %s\n", orig_uri);
    if (has_size) printf("Size: %llu\n", (unsigned long long)size);
    if (last_mod[0]) printf("Last-Modified: %s\n", last_mod);
    printf("\n");
    fflush(stdout);
}

static void apt_uri_failure(const char *orig_uri, const char *msg, const char *fail_reason, int transient) {
    if (g_test_mode) {
        fprintf(stderr, "[FAIL] %s: %s (%s)\n", orig_uri, msg, fail_reason[0] ? fail_reason : "-");
        return;
    }
    printf("400 URI Failure\nURI: %s\nMessage: %s\n", orig_uri, msg);
    if (fail_reason[0]) printf("FailReason: %s\n", fail_reason);
    if (transient) printf("Transient-Failure: true\n");
    printf("\n");
    fflush(stdout);
}

/* ---------------------------------------------------------------- Streaming Hash + File Writer */
struct dl_sink {
    int fd;
    uint64_t total;
    br_md5_context md5;
    br_sha1_context sha1;
    br_sha256_context sha256;
};

static int sink_write(struct dl_sink *s, const unsigned char *buf, size_t len) {
    if (!len) return 0;
    br_md5_update(&s->md5, buf, len);
    br_sha1_update(&s->sha1, buf, len);
    br_sha256_update(&s->sha256, buf, len);
    s->total += len;
    if (s->fd >= 0) {
        size_t off = 0;
        while (off < len) {
            ssize_t w = write(s->fd, buf + off, len - off);
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) return -1;
            off += (size_t)w;
        }
    }
    return 0;
}

/* Read streaming chunked transfer encoding */
static int read_chunked_stream(struct transport *t, const unsigned char *init, size_t init_n,
                               struct dl_sink *sink, char *err_msg, size_t err_cap) {
    unsigned char buf[IO_CHUNK];
    size_t blen = 0;
    size_t init_off = 0;

    /* Helper macro to refill buf from init first, then transport */
    enum { ST_SIZE, ST_DATA, ST_DATA_CRLF, ST_TRAILER, ST_DONE } st = ST_SIZE;
    uint64_t chunk_rem = 0;
    char line[128];
    size_t llen = 0;

    for (;;) {
        if (blen == 0) {
            if (init_off < init_n) {
                size_t take = init_n - init_off;
                if (take > sizeof buf) take = sizeof buf;
                memcpy(buf, init + init_off, take);
                init_off += take;
                blen = take;
            } else {
                int ceof = 0;
                int r = tr_read(t, buf, sizeof buf, &ceof);
                if (r <= 0) {
                    if (st == ST_DONE || (st == ST_TRAILER && ceof)) return 0;
                    snprintf(err_msg, err_cap, t->timed_out ? "Read timed out (chunked)" : "Truncated chunked response");
                    return -1;
                }
                blen = (size_t)r;
            }
        }

        size_t pos = 0;
        while (pos < blen) {
            if (st == ST_SIZE) {
                unsigned char c = buf[pos++];
                if (c == '\n') {
                    line[llen] = 0;
                    if (llen > 0 && line[llen - 1] == '\r') line[--llen] = 0;
                    char *semi = strchr(line, ';');
                    if (semi) *semi = 0;
                    char *p = line;
                    while (*p == ' ' || *p == '\t') p++;
                    if (!*p) { llen = 0; continue; }
                    char *end = NULL;
                    unsigned long long sz = strtoull(p, &end, 16);
                    if (end == p) {
                        snprintf(err_msg, err_cap, "Invalid chunk size header");
                        return -1;
                    }
                    llen = 0;
                    if (sz == 0) { st = ST_TRAILER; }
                    else { chunk_rem = sz; st = ST_DATA; }
                } else {
                    if (llen + 1 >= sizeof line) {
                        snprintf(err_msg, err_cap, "Chunk header too long");
                        return -1;
                    }
                    line[llen++] = (char)c;
                }
            } else if (st == ST_DATA) {
                size_t avail = blen - pos;
                size_t take = ((uint64_t)avail < chunk_rem) ? avail : (size_t)chunk_rem;
                if (sink_write(sink, buf + pos, take) < 0) {
                    snprintf(err_msg, err_cap, "Disk write error");
                    return -1;
                }
                pos += take;
                chunk_rem -= take;
                if (chunk_rem == 0) { llen = 0; st = ST_DATA_CRLF; }
            } else if (st == ST_DATA_CRLF) {
                unsigned char c = buf[pos++];
                if (c == '\n') { llen = 0; st = ST_SIZE; }
            } else if (st == ST_TRAILER) {
                unsigned char c = buf[pos++];
                if (c == '\n') {
                    if (llen == 0 || (llen == 1 && line[0] == '\r')) {
                        st = ST_DONE;
                        return 0;
                    }
                    llen = 0;
                } else if (llen + 1 < sizeof line) {
                    line[llen++] = (char)c;
                }
            } else {
                return 0;
            }
        }
        blen = 0;
    }
}

/* ---------------------------------------------------------------- Core HTTP/HTTPS Acquire */
enum {
    FETCH_OK = 0,
    FETCH_304 = 1,
    FETCH_REDIR = 2,
    FETCH_TLS_CERT_ERR = 3,
    FETCH_ERR = -1
};

static int fetch_attempt(
    const char *orig_uri,
    const struct purl *u,
    const char *filename,
    const char *ims,
    int index_file,
    int verify_peer,
    char *redir_loc, size_t redir_cap,
    char *out_lm, size_t out_lm_cap,
    uint64_t *out_size,
    char *md5_hex, char *sha1_hex, char *sha256_hex,
    char *err_msg, size_t err_cap,
    char *fail_reason, size_t fr_cap
) {
    struct transport tr;
    memset(&tr, 0, sizeof tr);
    tr.fd = -1;
    tr.timeout_ms = g_timeout_s * 1000;

    char st_msg[320];
    snprintf(st_msg, sizeof st_msg, "Connecting to %s", u->host);
    apt_status(orig_uri, st_msg);

    tr.fd = dial_tcp(u, tr.timeout_ms, err_msg, err_cap, fail_reason, fr_cap);
    if (tr.fd < 0) return FETCH_ERR;

    if (u->is_https) {
        load_anchors_once();
        if (tr_init_tls(&tr, u->host, verify_peer) != 0) {
            snprintf(err_msg, err_cap, "TLS initialization failed for %s", u->host);
            tr_close(&tr);
            return FETCH_ERR;
        }
    }

    char req[MAX_URL + 1024];
    int def_port = (u->is_https && !strcmp(u->port, "443")) || (!u->is_https && !strcmp(u->port, "80"));
    char host_hdr[300];
    if (def_port) safe_cpy(host_hdr, sizeof host_hdr, u->host);
    else snprintf(host_hdr, sizeof host_hdr, "%s:%s", u->host, u->port);

    int rlen = snprintf(
        req, sizeof req,
        "GET %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "User-Agent: %s\r\n"
        "X-Machine: %s\r\n"
        "X-Firmware: 6.1.4\r\n"
        "Accept: */*\r\n"
        "Accept-Encoding: identity\r\n"
        "%s"
        "%s%s%s"
        "Connection: close\r\n\r\n",
        u->path,
        host_hdr,
        g_user_agent,
        g_machine,
        index_file ? "Cache-Control: max-age=0\r\n" : "",
        ims[0] ? "If-Modified-Since: " : "",
        ims[0] ? ims : "",
        ims[0] ? "\r\n" : ""
    );
    if (rlen <= 0 || (size_t)rlen >= sizeof req) {
        snprintf(err_msg, err_cap, "HTTP request too large");
        tr_close(&tr);
        return FETCH_ERR;
    }

    if (tr_write_all(&tr, req, (size_t)rlen) != 0) {
        int tls_err = tr.is_tls ? br_ssl_engine_last_error(&tr.sc->eng) : 0;
        tr_close(&tr);
        if (tr.is_tls && verify_peer && !g_strict_tls && tls_err >= 32 && tls_err <= 63) {
            return FETCH_TLS_CERT_ERR;
        }
        if (tr.timed_out) {
            snprintf(err_msg, err_cap, "Connection timed out writing to %s", u->host);
            safe_cpy(fail_reason, fr_cap, "Timeout");
        } else if (tls_err) {
            snprintf(err_msg, err_cap, "TLS handshake failed for %s (BearSSL err %d)", u->host, tls_err);
        } else {
            snprintf(err_msg, err_cap, "Connection write error to %s", u->host);
        }
        return FETCH_ERR;
    }

    /* Read response headers (up to MAX_HDR) */
    unsigned char *hdr_buf = malloc(MAX_HDR + 1);
    if (!hdr_buf) { tr_close(&tr); snprintf(err_msg, err_cap, "Out of memory"); return FETCH_ERR; }
    size_t hlen = 0, hend = 0;
    while (hlen < MAX_HDR) {
        int ceof = 0;
        int n = tr_read(&tr, hdr_buf + hlen, MAX_HDR - hlen, &ceof);
        if (n <= 0) {
            int tls_err = tr.is_tls ? br_ssl_engine_last_error(&tr.sc->eng) : 0;
            free(hdr_buf);
            tr_close(&tr);
            if (tr.is_tls && verify_peer && !g_strict_tls && tls_err >= 32 && tls_err <= 63) {
                return FETCH_TLS_CERT_ERR;
            }
            if (tr.timed_out) {
                snprintf(err_msg, err_cap, "Read timed out waiting for %s", u->host);
                safe_cpy(fail_reason, fr_cap, "Timeout");
            } else if (tls_err) {
                snprintf(err_msg, err_cap, "TLS error from %s (BearSSL err %d)", u->host, tls_err);
            } else {
                snprintf(err_msg, err_cap, "Empty or truncated HTTP response from %s", u->host);
            }
            return FETCH_ERR;
        }
        hlen += (size_t)n;
        for (size_t i = 0; i + 3 < hlen; i++) {
            if (hdr_buf[i] == '\r' && hdr_buf[i + 1] == '\n' && hdr_buf[i + 2] == '\r' && hdr_buf[i + 3] == '\n') {
                hend = i + 4;
                break;
            }
        }
        if (hend) break;
    }
    if (!hend || hend < 12 || strncmp((const char *)hdr_buf, "HTTP/1.", 7) != 0) {
        free(hdr_buf);
        tr_close(&tr);
        snprintf(err_msg, err_cap, "Invalid HTTP response header from %s", u->host);
        return FETCH_ERR;
    }

    int status = atoi((const char *)hdr_buf + 9);
    char lm[128] = "", loc[MAX_URL + 1] = "", te[64] = "", cl[32] = "";
    hdr_get((const char *)hdr_buf, hend, "Last-Modified", lm, sizeof lm);
    hdr_get((const char *)hdr_buf, hend, "Location", loc, sizeof loc);
    hdr_get((const char *)hdr_buf, hend, "Transfer-Encoding", te, sizeof te);
    hdr_get((const char *)hdr_buf, hend, "Content-Length", cl, sizeof cl);

    if ((status == 301 || status == 302 || status == 303 || status == 307 || status == 308) && loc[0]) {
        safe_cpy(redir_loc, redir_cap, loc);
        free(hdr_buf);
        tr_close(&tr);
        return FETCH_REDIR;
    }

    if (status == 304) {
        safe_cpy(out_lm, out_lm_cap, lm[0] ? lm : ims);
        free(hdr_buf);
        tr_close(&tr);
        return FETCH_304;
    }

    if (status != 200) {
        char status_line[160] = "";
        const char *eol = memchr(hdr_buf, '\n', hend);
        size_t sl = eol ? (size_t)(eol - (const char *)hdr_buf) : hend;
        if (sl >= sizeof status_line) sl = sizeof status_line - 1;
        memcpy(status_line, hdr_buf, sl);
        status_line[sl] = 0;
        trim_crlf(status_line);
        snprintf(err_msg, err_cap, "%s", status_line[0] ? status_line : "HTTP error");
        free(hdr_buf);
        tr_close(&tr);
        return FETCH_ERR;
    }

    int has_cl = 0;
    uint64_t want_cl = 0;
    if (cl[0]) {
        char *end = NULL;
        want_cl = strtoull(cl, &end, 10);
        if (end && *end == 0) has_cl = 1;
    }

    safe_cpy(out_lm, out_lm_cap, lm);
    apt_uri_start(orig_uri, has_cl, want_cl, lm);

    struct dl_sink sink;
    memset(&sink, 0, sizeof sink);
    br_md5_init(&sink.md5);
    br_sha1_init(&sink.sha1);
    br_sha256_init(&sink.sha256);

    if (filename && filename[0]) {
        sink.fd = open(filename, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (sink.fd < 0) {
            snprintf(err_msg, err_cap, "Cannot open output file '%s' (errno=%d)", filename, errno);
            free(hdr_buf);
            tr_close(&tr);
            return FETCH_ERR;
        }
    } else {
        sink.fd = -1;
    }

    const unsigned char *rem = hdr_buf + hend;
    size_t rem_n = hlen - hend;
    int rc = 0;

    if (te[0] && has_substr_ci(te, "chunked")) {
        rc = read_chunked_stream(&tr, rem, rem_n, &sink, err_msg, err_cap);
    } else if (has_cl) {
        size_t take = ((uint64_t)rem_n > want_cl) ? (size_t)want_cl : rem_n;
        if (sink_write(&sink, rem, take) < 0) {
            snprintf(err_msg, err_cap, "Disk write error");
            rc = -1;
        }
        unsigned char io[IO_CHUNK];
        while (rc == 0 && sink.total < want_cl) {
            uint64_t need = want_cl - sink.total;
            size_t ask = (need > sizeof io) ? sizeof io : (size_t)need;
            int ceof = 0;
            int n = tr_read(&tr, io, ask, &ceof);
            if (n <= 0) {
                snprintf(err_msg, err_cap, tr.timed_out ? "Read timed out" : "Connection closed before Content-Length");
                if (tr.timed_out) safe_cpy(fail_reason, fr_cap, "Timeout");
                rc = -1;
                break;
            }
            if (sink_write(&sink, io, (size_t)n) < 0) {
                snprintf(err_msg, err_cap, "Disk write error");
                rc = -1;
                break;
            }
        }
    } else {
        if (sink_write(&sink, rem, rem_n) < 0) {
            snprintf(err_msg, err_cap, "Disk write error");
            rc = -1;
        }
        unsigned char io[IO_CHUNK];
        while (rc == 0) {
            int ceof = 0;
            int n = tr_read(&tr, io, sizeof io, &ceof);
            if (n <= 0) {
                if (ceof) break;
                snprintf(err_msg, err_cap, tr.timed_out ? "Read timed out" : "Connection error during download");
                if (tr.timed_out) safe_cpy(fail_reason, fr_cap, "Timeout");
                rc = -1;
                break;
            }
            if (sink_write(&sink, io, (size_t)n) < 0) {
                snprintf(err_msg, err_cap, "Disk write error");
                rc = -1;
                break;
            }
        }
    }

    if (sink.fd >= 0) close(sink.fd);
    free(hdr_buf);
    tr_close(&tr);

    if (rc != 0) {
        if (filename && filename[0]) unlink(filename);
        return FETCH_ERR;
    }

    unsigned char d_md5[16], d_sha1[20], d_sha256[32];
    br_md5_out(&sink.md5, d_md5);
    br_sha1_out(&sink.sha1, d_sha1);
    br_sha256_out(&sink.sha256, d_sha256);
    to_hex(d_md5, 16, md5_hex);
    to_hex(d_sha1, 20, sha1_hex);
    to_hex(d_sha256, 32, sha256_hex);
    *out_size = sink.total;
    return FETCH_OK;
}

static int acquire_uri(const char *orig_uri, const char *filename, const char *ims, int index_file) {
    char cur_url[MAX_URL + 1];
    safe_cpy(cur_url, sizeof cur_url, orig_uri);

    char err_msg[320] = "", fail_reason[64] = "";
    char out_lm[128] = "";
    uint64_t out_size = 0;
    char md5_hex[33] = "", sha1_hex[41] = "", sha256_hex[65] = "";

    for (int hop = 0; hop <= MAX_REDIR; hop++) {
        struct purl u;
        if (!parse_url(cur_url, &u)) {
            apt_uri_failure(orig_uri, "Invalid HTTP/HTTPS URI", "", 0);
            return -1;
        }
        char redir_loc[MAX_URL + 1] = "";
        err_msg[0] = 0; fail_reason[0] = 0;

        int rc = fetch_attempt(
            orig_uri, &u, filename, ims, index_file, /*verify_peer=*/1,
            redir_loc, sizeof redir_loc, out_lm, sizeof out_lm, &out_size,
            md5_hex, sha1_hex, sha256_hex, err_msg, sizeof err_msg, fail_reason, sizeof fail_reason
        );

        if (rc == FETCH_TLS_CERT_ERR && !g_strict_tls) {
            /* Legacy iOS 6 Cydia repo with expired/old CA cert: retry TLS 1.2 skipping CA chain check */
            err_msg[0] = 0; fail_reason[0] = 0; redir_loc[0] = 0;
            rc = fetch_attempt(
                orig_uri, &u, filename, ims, index_file, /*verify_peer=*/0,
                redir_loc, sizeof redir_loc, out_lm, sizeof out_lm, &out_size,
                md5_hex, sha1_hex, sha256_hex, err_msg, sizeof err_msg, fail_reason, sizeof fail_reason
            );
        }

        if (rc == FETCH_REDIR) {
            if (hop == MAX_REDIR) {
                apt_uri_failure(orig_uri, "Too many HTTP redirects", "", 0);
                return -1;
            }
            char next_url[MAX_URL + 1];
            resolve_redirect(&u, redir_loc, next_url, sizeof next_url);
            safe_cpy(cur_url, sizeof cur_url, next_url);
            continue;
        }

        if (rc == FETCH_304) {
            if (g_test_mode) {
                fprintf(stderr, "[DONE 304 IMS-Hit] %s lm=%s\n", orig_uri, out_lm);
                return 0;
            }
            printf("201 URI Done\nURI: %s\nFilename: %s\n", orig_uri, filename);
            if (out_lm[0]) printf("Last-Modified: %s\n", out_lm);
            printf("IMS-Hit: true\n\n");
            fflush(stdout);
            return 0;
        }

        if (rc == FETCH_OK) {
            if (g_test_mode) {
                printf("OK %llu bytes\nMD5:    %s\nSHA1:   %s\nSHA256: %s\n",
                       (unsigned long long)out_size, md5_hex, sha1_hex, sha256_hex);
                return 0;
            }
            printf("201 URI Done\nURI: %s\nFilename: %s\nSize: %llu\n",
                   orig_uri, filename, (unsigned long long)out_size);
            if (out_lm[0]) printf("Last-Modified: %s\n", out_lm);
            printf("MD5-Hash: %s\nMD5Sum-Hash: %s\nSHA1-Hash: %s\nSHA256-Hash: %s\n\n",
                   md5_hex, md5_hex, sha1_hex, sha256_hex);
            fflush(stdout);
            return 0;
        }

        int transient = (!strcmp(fail_reason, "Timeout") || !strcmp(fail_reason, "TmpResolveFailure"));
        apt_uri_failure(orig_uri, err_msg[0] ? err_msg : "Download failed", fail_reason, transient);
        return -1;
    }

    apt_uri_failure(orig_uri, "Too many HTTP redirects", "", 0);
    return -1;
}

/* ---------------------------------------------------------------- APT Stdin Message Loop */
static void handle_config_item(const char *val) {
    const char *eq = strchr(val, '=');
    if (!eq) return;
    size_t klen = (size_t)(eq - val);
    const char *v = eq + 1;
    if ((klen == 22 && !strncasecmp(val, "Acquire::http::Timeout", 22)) ||
        (klen == 23 && !strncasecmp(val, "Acquire::https::Timeout", 23))) {
        int t = atoi(v);
        if (t >= 3 && t <= 60) g_timeout_s = t;
    } else if ((klen == 25 && !strncasecmp(val, "Acquire::http::User-Agent", 25)) ||
               (klen == 26 && !strncasecmp(val, "Acquire::https::User-Agent", 26))) {
        if (*v) safe_cpy(g_user_agent, sizeof g_user_agent, v);
    } else if (klen == 27 && !strncasecmp(val, "Acquire::https::Verify-Peer", 27)) {
        if (!strcasecmp(v, "true") || !strcmp(v, "1")) g_strict_tls = 1;
    }
}

int main(int argc, char **argv) {
    signal(SIGPIPE, SIG_IGN);

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--strict-tls")) {
            g_strict_tls = 1;
        } else if (!strcmp(argv[i], "--timeout") && i + 1 < argc) {
            int t = atoi(argv[++i]);
            if (t >= 1 && t <= 60) g_timeout_s = t;
        } else if (!strcmp(argv[i], "--test") && i + 1 < argc) {
            g_test_mode = 1;
            const char *url = argv[++i];
            const char *out = (i + 1 < argc && argv[i + 1][0] != '-') ? argv[++i] : "";
            return acquire_uri(url, out, "", 0) == 0 ? 0 : 1;
        }
    }

    /* Emit APT method capabilities immediately */
    printf("100 Capabilities\nVersion: 1.2\nSend-Config: true\n\n");
    fflush(stdout);

    char line[4096];
    int code = 0;
    char uri[MAX_URL + 1] = "";
    char filename[1024] = "";
    char last_mod[128] = "";
    int index_file = 0;

    while (fgets(line, sizeof line, stdin)) {
        trim_crlf(line);
        if (line[0] == 0) {
            if (code == 600 && uri[0] && filename[0]) {
                acquire_uri(uri, filename, last_mod, index_file);
            }
            code = 0;
            uri[0] = 0;
            filename[0] = 0;
            last_mod[0] = 0;
            index_file = 0;
            continue;
        }
        if (code == 0) {
            code = atoi(line);
            continue;
        }
        char *col = strchr(line, ':');
        if (!col) continue;
        *col = 0;
        const char *val = skip_ws(col + 1);
        if (code == 601 && !strcasecmp(line, "Config-Item")) {
            handle_config_item(val);
        } else if (code == 600) {
            if (!strcasecmp(line, "URI")) safe_cpy(uri, sizeof uri, val);
            else if (!strcasecmp(line, "Filename")) safe_cpy(filename, sizeof filename, val);
            else if (!strcasecmp(line, "Last-Modified")) safe_cpy(last_mod, sizeof last_mod, val);
            else if (!strcasecmp(line, "Index-File") && !strcasecmp(val, "true")) index_file = 1;
        }
    }
    return 0;
}
