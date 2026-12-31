/* Minimal POSIX cyclic runtime + Modbus TCP server for MatIEC-compiled C code.
 * Links directly against iec2c-generated Config0.c / Res0.c / POUS.c.
 *
 * Address map (identical to OpenPLC v3 sorter.st):
 *   Discrete Inputs (%IX0.0..2) : addr 0=enable, 1=route_bit, 2=sensor_present
 *   Coils           (%QX0.0..2) : addr 0=motor,  1=gate_a,    2=gate_b
 *   Holding Regs    (%QW0..)    : addr 0=heartbeat, 1=last_dt_us, 2=max_dt_us,
 *                                 addr 3=overruns, 4=scan_seq_lo, 5=scan_seq_hi
 *   (Also allows FC5/FC15 write to discrete-input mirror via coil offset 100..102
 *    or FC6/FC16 write to holding register 100 bitmask: b0=en, b1=route, b2=present.)
 */

#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "iec_std_lib.h"

/* Located variables required by MatIEC-generated POUS.c / Res0.c */
static IEC_BOOL var_ix0_0 = 0, var_ix0_1 = 0, var_ix0_2 = 0;
static IEC_BOOL var_qx0_0 = 0, var_qx0_1 = 0, var_qx0_2 = 0;
static IEC_INT  var_qw0   = 0;

IEC_BOOL *__IX0_0 = &var_ix0_0;
IEC_BOOL *__IX0_1 = &var_ix0_1;
IEC_BOOL *__IX0_2 = &var_ix0_2;
IEC_BOOL *__QX0_0 = &var_qx0_0;
IEC_BOOL *__QX0_1 = &var_qx0_1;
IEC_BOOL *__QX0_2 = &var_qx0_2;
IEC_INT  *__QW0   = &var_qw0;

extern void config_init__(void);
extern void config_run__(unsigned long tick);
extern unsigned long long common_ticktime__;

/* IEC current time global expected by iec_std_lib */
TIME __CURRENT_TIME = {0, 0};

static volatile sig_atomic_t g_stop = 0;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

static uint64_t g_scan_seq = 0;
static uint32_t g_last_dt_us = 10000;
static uint32_t g_max_dt_us = 0;
static uint32_t g_overruns = 0;
static uint32_t g_in_mask = 0;      /* b0=enable, b1=route_bit, b2=present */
static uint32_t g_out_mask = 0;     /* b0=motor, b1=gate_a, b2=gate_b */
static int16_t  g_heartbeat = 0;
static int64_t  g_last_scan_ns = 0;
static uint64_t g_period_ns = 10000000ULL;

static void on_sig(int s) { (void)s; g_stop = 1; }

static int64_t now_mono_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void add_ns(struct timespec *ts, uint64_t ns) {
    ts->tv_nsec += (long)(ns % 1000000000ULL);
    ts->tv_sec  += (time_t)(ns / 1000000000ULL);
    if (ts->tv_nsec >= 1000000000L) {
        ts->tv_nsec -= 1000000000L;
        ts->tv_sec  += 1;
    }
}

static void *plc_loop(void *arg) {
    (void)arg;
    struct timespec next;
    clock_gettime(CLOCK_MONOTONIC, &next);
    int64_t prev_ns = (int64_t)next.tv_sec * 1000000000LL + next.tv_nsec;
    unsigned long tick = 0;

    while (!g_stop) {
        add_ns(&next, g_period_ns);
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR && !g_stop) {}
        if (g_stop) break;

        int64_t cur_ns = now_mono_ns();
        int64_t dt_ns = cur_ns - prev_ns;
        prev_ns = cur_ns;

        __CURRENT_TIME.tv_sec = cur_ns / 1000000000LL;
        __CURRENT_TIME.tv_nsec = cur_ns % 1000000000LL;

        pthread_mutex_lock(&g_lock);
        var_ix0_0 = (g_in_mask & 1u) ? 1 : 0;
        var_ix0_1 = (g_in_mask & 2u) ? 1 : 0;
        var_ix0_2 = (g_in_mask & 4u) ? 1 : 0;

        config_run__(tick++);

        g_out_mask = (var_qx0_0 ? 1u : 0u) | (var_qx0_1 ? 2u : 0u) | (var_qx0_2 ? 4u : 0u);
        g_heartbeat = var_qw0;
        g_scan_seq++;
        g_last_scan_ns = cur_ns;
        uint32_t dt_us = (dt_ns > 0) ? (uint32_t)(dt_ns / 1000LL) : 0;
        g_last_dt_us = dt_us;
        if (dt_us > g_max_dt_us) g_max_dt_us = dt_us;
        if ((uint64_t)dt_ns > g_period_ns + 2000000ULL) g_overruns++;
        pthread_mutex_unlock(&g_lock);
    }
    return NULL;
}

static int read_exact(int fd, uint8_t *buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        ssize_t r = recv(fd, buf + got, n - got, 0);
        if (r <= 0) return -1;
        got += (size_t)r;
    }
    return 0;
}

static int write_all(int fd, const uint8_t *buf, size_t n) {
    size_t sent = 0;
    while (sent < n) {
        ssize_t r = send(fd, buf + sent, n - sent, MSG_NOSIGNAL);
        if (r <= 0) return -1;
        sent += (size_t)r;
    }
    return 0;
}

static uint16_t get_be16(const uint8_t *p) { return ((uint16_t)p[0] << 8) | p[1]; }
static void put_be16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)(v & 0xFF); }

static uint16_t read_reg(uint16_t addr) {
    switch (addr) {
        case 0: return (uint16_t)g_heartbeat;
        case 1: return (uint16_t)(g_last_dt_us & 0xFFFFu);
        case 2: return (uint16_t)(g_max_dt_us & 0xFFFFu);
        case 3: return (uint16_t)(g_overruns & 0xFFFFu);
        case 4: return (uint16_t)(g_scan_seq & 0xFFFFu);
        case 5: return (uint16_t)((g_scan_seq >> 16) & 0xFFFFu);
        case 6: return (uint16_t)((g_last_scan_ns / 1000LL) & 0xFFFFu);
        case 7: return (uint16_t)(((g_last_scan_ns / 1000LL) >> 16) & 0xFFFFu);
        case 8: return (uint16_t)(g_out_mask & 0xFFFFu);
        case 100: return (uint16_t)(g_in_mask & 0xFFFFu);
        default: return 0;
    }
}

static int read_coil_bit(uint16_t addr, int discrete) {
    if (discrete) {
        return (addr < 3) ? (int)((g_in_mask >> addr) & 1u) : 0;
    }
    if (addr < 3) return (int)((g_out_mask >> addr) & 1u);
    if (addr >= 100 && addr < 103) return (int)((g_in_mask >> (addr - 100)) & 1u);
    return 0;
}

static void write_coil_bit(uint16_t addr, int val) {
    if (addr >= 100 && addr < 103) {
        uint32_t bit = 1u << (addr - 100);
        if (val) g_in_mask |= bit; else g_in_mask &= ~bit;
    } else if (addr < 3) {
        uint32_t bit = 1u << addr;
        if (val) g_in_mask |= bit; else g_in_mask &= ~bit;
    }
}

static void *handle_client(void *arg) {
    int fd = *(int *)arg;
    free(arg);
    uint8_t hdr[7];
    uint8_t pdu[260];
    uint8_t resp[268];

    while (!g_stop) {
        if (read_exact(fd, hdr, 7) < 0) break;
        uint16_t tid = get_be16(hdr);
        uint16_t proto = get_be16(hdr + 2);
        uint16_t len = get_be16(hdr + 4);
        uint8_t unit = hdr[6];
        if (proto != 0 || len < 2 || len > 260) break;
        if (read_exact(fd, pdu, len - 1) < 0) break;

        uint8_t fc = pdu[0];
        uint16_t rlen = 0;
        resp[7] = fc;

        pthread_mutex_lock(&g_lock);
        if (fc == 1 || fc == 2) { /* Read Coils / Discrete Inputs */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t qty  = get_be16(pdu + 3);
            if (qty == 0 || qty > 128) {
                resp[7] = fc | 0x80; resp[8] = 3; rlen = 2;
            } else {
                uint8_t nb = (uint8_t)((qty + 7) / 8);
                resp[8] = nb;
                memset(resp + 9, 0, nb);
                for (uint16_t i = 0; i < qty; i++) {
                    if (read_coil_bit((uint16_t)(addr + i), fc == 2))
                        resp[9 + i / 8] |= (uint8_t)(1u << (i % 8));
                }
                rlen = (uint16_t)(2 + nb);
            }
        } else if (fc == 3 || fc == 4) { /* Read Holding / Input Registers */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t qty  = get_be16(pdu + 3);
            if (qty == 0 || qty > 64) {
                resp[7] = fc | 0x80; resp[8] = 3; rlen = 2;
            } else {
                resp[8] = (uint8_t)(qty * 2);
                for (uint16_t i = 0; i < qty; i++)
                    put_be16(resp + 9 + i * 2, read_reg((uint16_t)(addr + i)));
                rlen = (uint16_t)(2 + qty * 2);
            }
        } else if (fc == 5) { /* Write Single Coil */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t val  = get_be16(pdu + 3);
            write_coil_bit(addr, val != 0);
            memcpy(resp + 7, pdu, 5);
            rlen = 5;
        } else if (fc == 6) { /* Write Single Register */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t val  = get_be16(pdu + 3);
            if (addr == 100) g_in_mask = val & 0x7u;
            memcpy(resp + 7, pdu, 5);
            rlen = 5;
        } else if (fc == 15) { /* Write Multiple Coils */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t qty  = get_be16(pdu + 3);
            for (uint16_t i = 0; i < qty; i++) {
                int bit = (pdu[6 + i / 8] >> (i % 8)) & 1;
                write_coil_bit((uint16_t)(addr + i), bit);
            }
            memcpy(resp + 7, pdu, 5);
            rlen = 5;
        } else if (fc == 16) { /* Write Multiple Registers */
            uint16_t addr = get_be16(pdu + 1);
            uint16_t qty  = get_be16(pdu + 3);
            for (uint16_t i = 0; i < qty; i++) {
                uint16_t val = get_be16(pdu + 6 + i * 2);
                if (addr + i == 100) g_in_mask = val & 0x7u;
            }
            memcpy(resp + 7, pdu, 5);
            rlen = 5;
        } else {
            resp[7] = fc | 0x80; resp[8] = 1; rlen = 2;
        }
        pthread_mutex_unlock(&g_lock);

        put_be16(resp, tid);
        put_be16(resp + 2, 0);
        put_be16(resp + 4, (uint16_t)(rlen + 1));
        resp[6] = unit;
        if (write_all(fd, resp, (size_t)(7 + rlen)) < 0) break;
    }
    close(fd);
    return NULL;
}

int main(int argc, char **argv) {
    int port = 15021;
    if (argc > 1) port = atoi(argv[1]);
    if (argc > 2) g_period_ns = (uint64_t)strtoull(argv[2], NULL, 10);

    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);
    signal(SIGPIPE, SIG_IGN);

    config_init__();
    if (common_ticktime__ > 0 && argc <= 2) g_period_ns = common_ticktime__;

    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("socket"); return 1; }
    int opt = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in sa;
    memset(&sa, 0, sizeof(sa));
    sa.sin_family = AF_INET;
    sa.sin_port = htons((uint16_t)port);
    sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) < 0) { perror("bind"); return 1; }
    if (listen(srv, 8) < 0) { perror("listen"); return 1; }

    pthread_t th;
    pthread_create(&th, NULL, plc_loop, NULL);
    fprintf(stderr, "beremiz-matiec runtime listening on 127.0.0.1:%d (period=%llu ns)\n",
            port, (unsigned long long)g_period_ns);

    while (!g_stop) {
        struct sockaddr_in cli;
        socklen_t clen = sizeof(cli);
        int *cfd = malloc(sizeof(int));
        if (!cfd) break;
        *cfd = accept(srv, (struct sockaddr *)&cli, &clen);
        if (*cfd < 0) {
            free(cfd);
            if (errno == EINTR) continue;
            break;
        }
        pthread_t ct;
        pthread_create(&ct, NULL, handle_client, cfd);
        pthread_detach(ct);
    }
    g_stop = 1;
    close(srv);
    pthread_join(th, NULL);
    return 0;
}
