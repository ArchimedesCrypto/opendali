// Minimal host-side Arduino API used by SerialBridge.ino.
#pragma once
#include <cstdint>
#include <iostream>

#define F(x) x
enum { LOW, HIGH, OUTPUT, INPUT, HEX };
inline void pinMode(int, int) {}
uint32_t micros();
void digitalWrite(int pin, int level);
int digitalRead(int pin);

struct SerialPort {
    void begin(int) {}
    bool available() { return std::cin.peek() != EOF; }
    int read() { return std::cin.get(); }
    void print(char c) { std::cout << c; }
    void println(const char *s) { std::cout << s << "\r\n" << std::flush; }
    void println(uint8_t b, int) {
        std::cout << std::hex << std::uppercase << int(b) << std::dec;
        println("");
    }
};
extern SerialPort Serial;
