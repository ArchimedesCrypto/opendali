/* Optional simavr integration. Exercise the compiled Uno image via UART0,
 * observe D3 edges in CPU cycles, and supply a synthetic D2 reply. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "dali.h"
#include <simavr/avr_ioport.h>
#include <simavr/avr_uart.h>
#include <simavr/sim_elf.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>

static avr_t *cpu;
static avr_irq_t *uart_in, *rx;
static char line[80];
static unsigned used, edges;
static uint64_t times[128];
static unsigned values[128];

static void on_tx(struct avr_irq_t *irq, uint32_t value, void *param) {
    (void)irq;
    (void)param;
    if (!edges && value & 1)
        return;
    assert(edges < 128);
    times[edges] = cpu->cycle;
    values[edges++] = value & 1;
}

static void on_uart(struct avr_irq_t *irq, uint32_t value, void *param) {
    (void)irq;
    (void)param;
    assert(used < sizeof line - 1);
    line[used++] = (char)value;
    line[used] = 0;
}

static void until(uint64_t cycle) {
    while (cpu->cycle < cycle) {
        int s = avr_run(cpu);
        assert(s != cpu_Crashed && s != cpu_Done);
    }
}

static void request(const char *text, int reply, const char *expected) {
    used = 0;
    edges = 0;
    line[0] = 0;
    while (*text) {
        avr_raise_irq(uart_in, *text++);
        until(cpu->cycle + 3200);
    }
    if (reply >= 0) {
        uint64_t limit = cpu->cycle + 16 * 30000;
        while (!edges && cpu->cycle < limit)
            until(cpu->cycle + 100);
        assert(edges);
        uint8_t samples[24];
        dali_encode(dali_raw(8, reply), samples, sizeof samples);
        for (unsigned i = 0; i < 24; ++i) {
            until(times[0] + 16 * (24667 + dali_offset_us(i)));
            avr_raise_irq(rx, samples[i]);
        }
    }
    uint64_t end = cpu->cycle + 16 * 120000;
    while ((!used || line[used - 1] != '\n') && cpu->cycle < end)
        until(cpu->cycle + 100);
    if (strcmp(line, expected)) {
        fprintf(stderr, "Got %s instead of %s (%u edges)\n", line, expected, edges);
        assert(0);
    }
}

static void check_wave(dali_frame frame, int copies) {
    uint8_t samples[56];
    size_t n = dali_encode(frame, samples, sizeof samples);
    unsigned k = 0;
    for (int copy = 0; copy < copies; ++copy) {
        assert(k < edges);
        uint64_t first = times[k];
        if (copy)
            assert(first - times[0] < 16 * 100000 && first - times[0] >= 16 * 36000);
        for (size_t i = 0; i < n; ++i) {
            if (i && samples[i] == samples[i - 1])
                continue;
            assert(k < edges && values[k] == samples[i]);
            int delta = (int)(times[k] - first) - 16 * (int)dali_offset_us(i);
            if (delta < -16 * 20 || delta > 16 * 20) {
                fprintf(stderr, "edge %u at half-bit %zu, phase error %.2f us\n", k, i,
                        delta / 16.);
                assert(0);
            }
            ++k;
        }
    }
    assert(k == edges);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    elf_firmware_t firmware = {0};
    assert(elf_read_firmware(argv[1], &firmware) == 0);
    cpu = avr_make_mcu_by_name("atmega328p");
    assert(cpu && avr_init(cpu) == 0);
    cpu->frequency = 16000000;
    avr_load_firmware(cpu, &firmware);
    uart_in = avr_io_getirq(cpu, AVR_IOCTL_UART_GETIRQ('0'), UART_IRQ_INPUT);
    rx = avr_io_getirq(cpu, AVR_IOCTL_IOPORT_GETIRQ('D'), IOPORT_IRQ_PIN2);
    avr_irq_register_notify(avr_io_getirq(cpu, AVR_IOCTL_IOPORT_GETIRQ('D'), IOPORT_IRQ_PIN3),
                            on_tx, NULL);
    avr_irq_register_notify(avr_io_getirq(cpu, AVR_IOCTL_UART_GETIRQ('0'), UART_IRQ_OUTPUT),
                            on_uart, NULL);
    uint32_t flags = 0;
    avr_ioctl(cpu, AVR_IOCTL_UART_SET_FLAGS('0'), &flags);
    until(160000);
    avr_raise_irq(rx, 1);
    request("?\n", -1, "OpenDALI/1\r\n");
    assert(!edges);
    request("W00A0\n", -1, "OK\r\n");
    check_wave(dali_raw(16, 0x00a0), 1);
    request("R0163\n", -1, "OK\r\n");
    check_wave(dali_raw(16, 0x0163), 2);
    request("W030001\n", -1, "OK\r\n");
    check_wave(dali_raw(24, 0x030001), 1);
    request("Q01A0\n", -1, "NONE\r\n");
    for (unsigned value = 0; value < 256; ++value) {
        char expected[5];
        snprintf(expected, sizeof expected, "%02X\r\n", value);
        request("Q01A0\n", value, expected);
        check_wave(dali_raw(16, 0x01a0), 1);
    }
    avr_raise_irq(rx, 0);
    request("W0100\n", -1, "ERR BUSY\r\n");
    assert(!edges);
    avr_terminate(cpu);
    puts("Uno firmware timing and serial checks passed");
    return 0;
}
