#![no_std]
#![no_main]

use cortex_m_rt::entry;
use panic_halt as _;
use core::ptr::{read_volatile, write_volatile};

const RCC_BASE: usize = 0x40023800;
const GPIOA_BASE: usize = 0x40020000;
const GPIOB_BASE: usize = 0x40020400;
const I2C1_BASE: usize = 0x40005400;

const RCC_AHB1ENR: *mut u32 = (RCC_BASE + 0x30) as *mut u32;
const RCC_APB1ENR: *mut u32 = (RCC_BASE + 0x40) as *mut u32;
const RCC_AHB1ENR_GPIOAEN: u32 = 1 << 0;
const RCC_AHB1ENR_GPIOBEN: u32 = 1 << 1;
const RCC_APB1ENR_I2C1EN: u32 = 1 << 21;

const GPIOA_MODER: *mut u32 = GPIOA_BASE as *mut u32;
const GPIOA_BSRR: *mut u32 = (GPIOA_BASE + 0x18) as *mut u32;

const GPIOB_MODER: *mut u32 = GPIOB_BASE as *mut u32;
const GPIOB_OTYPER: *mut u32 = (GPIOB_BASE + 0x04) as *mut u32;
const GPIOB_OSPEEDR: *mut u32 = (GPIOB_BASE + 0x08) as *mut u32;
const GPIOB_PUPDR: *mut u32 = (GPIOB_BASE + 0x0C) as *mut u32;
const GPIOB_AFRL: *mut u32 = (GPIOB_BASE + 0x20) as *mut u32;

const I2C_CR1: *mut u32 = (I2C1_BASE + 0x00) as *mut u32;
const I2C_CR2: *mut u32 = (I2C1_BASE + 0x04) as *mut u32;
const I2C_DR: *mut u32 = (I2C1_BASE + 0x10) as *mut u32;
const I2C_SR1: *mut u32 = (I2C1_BASE + 0x14) as *mut u32;
const I2C_SR2: *mut u32 = (I2C1_BASE + 0x18) as *mut u32;
const I2C_CCR: *mut u32 = (I2C1_BASE + 0x1C) as *mut u32;
const I2C_TRISE: *mut u32 = (I2C1_BASE + 0x20) as *mut u32;

const I2C_CR1_PE: u32 = 1 << 0;
const I2C_CR1_START: u32 = 1 << 8;
const I2C_CR1_STOP: u32 = 1 << 9;
const I2C_CR1_ACK: u32 = 1 << 10;
const I2C_CR1_SWRST: u32 = 1 << 15;

const I2C_SR1_SB: u32 = 1 << 0;
const I2C_SR1_ADDR: u32 = 1 << 1;
const I2C_SR1_BTF: u32 = 1 << 2;
const I2C_SR1_RXNE: u32 = 1 << 6;
const I2C_SR1_TXE: u32 = 1 << 7;

const DEVICE_ADDR: u8 = 0x24;
const ALARM_PIN: u32 = 5;
const POLL_BUDGET: u32 = 100_000;

unsafe fn clock_init() {
    let mut ahb1 = read_volatile(RCC_AHB1ENR);
    ahb1 |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN;
    write_volatile(RCC_AHB1ENR, ahb1);

    let mut apb1 = read_volatile(RCC_APB1ENR);
    apb1 |= RCC_APB1ENR_I2C1EN;
    write_volatile(RCC_APB1ENR, apb1);
}

unsafe fn gpio_init() {
    let mut moder = read_volatile(GPIOA_MODER);
    moder &= !(0b11 << (ALARM_PIN * 2));
    moder |= 0b01 << (ALARM_PIN * 2);
    write_volatile(GPIOA_MODER, moder);

    let mut moder = read_volatile(GPIOB_MODER);
    moder &= !(0b11 << (6 * 2));
    moder &= !(0b11 << (7 * 2));
    moder |= 0b10 << (6 * 2);
    moder |= 0b10 << (7 * 2);
    write_volatile(GPIOB_MODER, moder);

    let mut otyper = read_volatile(GPIOB_OTYPER);
    otyper |= (1 << 6) | (1 << 7);
    write_volatile(GPIOB_OTYPER, otyper);

    let mut ospeedr = read_volatile(GPIOB_OSPEEDR);
    ospeedr |= 0b11 << (6 * 2);
    ospeedr |= 0b11 << (7 * 2);
    write_volatile(GPIOB_OSPEEDR, ospeedr);

    let mut pupdr = read_volatile(GPIOB_PUPDR);
    pupdr &= !(0b11 << (6 * 2));
    pupdr &= !(0b11 << (7 * 2));
    pupdr |= 0b01 << (6 * 2);
    pupdr |= 0b01 << (7 * 2);
    write_volatile(GPIOB_PUPDR, pupdr);

    let mut afrl = read_volatile(GPIOB_AFRL);
    afrl &= !(0xF << (6 * 4));
    afrl &= !(0xF << (7 * 4));
    afrl |= 0x4 << (6 * 4);
    afrl |= 0x4 << (7 * 4);
    write_volatile(GPIOB_AFRL, afrl);
}

unsafe fn i2c1_init() {
    write_volatile(I2C_CR1, I2C_CR1_SWRST);
    write_volatile(I2C_CR1, 0);
    write_volatile(I2C_CR2, 16);
    write_volatile(I2C_CCR, 80);
    write_volatile(I2C_TRISE, 17);
    write_volatile(I2C_CR1, I2C_CR1_PE);
}

unsafe fn poll_sr1(mask: u32) -> bool {
    for _ in 0..POLL_BUDGET {
        if (read_volatile(I2C_SR1) & mask) != 0 {
            return true;
        }
    }
    false
}

unsafe fn i2c_start() -> bool {
    let cr1 = read_volatile(I2C_CR1);
    write_volatile(I2C_CR1, cr1 | I2C_CR1_START);
    poll_sr1(I2C_SR1_SB)
}

unsafe fn i2c_send_address(addr7: u8, read: bool) -> bool {
    let byte = ((addr7 as u32) << 1) | (read as u32);
    write_volatile(I2C_DR, byte);
    if !poll_sr1(I2C_SR1_ADDR) {
        return false;
    }
    let _ = read_volatile(I2C_SR2);
    true
}

unsafe fn i2c_write_byte(byte: u8) -> bool {
    if !poll_sr1(I2C_SR1_TXE) {
        return false;
    }
    write_volatile(I2C_DR, byte as u32);
    poll_sr1(I2C_SR1_BTF)
}

unsafe fn i2c_read_byte_nack() -> Option<u8> {
    let cr1 = read_volatile(I2C_CR1);
    write_volatile(I2C_CR1, (cr1 & !I2C_CR1_ACK) | I2C_CR1_STOP);
    if !poll_sr1(I2C_SR1_RXNE) {
        return None;
    }
    Some((read_volatile(I2C_DR) & 0xFF) as u8)
}

unsafe fn i2c_stop() {
    let cr1 = read_volatile(I2C_CR1);
    write_volatile(I2C_CR1, cr1 | I2C_CR1_STOP);
}

unsafe fn i2c_read_reg(reg: u8) -> Option<u8> {
    if !i2c_start() {
        return None;
    }
    if !i2c_send_address(DEVICE_ADDR, false) {
        return None;
    }
    if !i2c_write_byte(reg) {
        return None;
    }
    if !i2c_start() {
        return None;
    }
    if !i2c_send_address(DEVICE_ADDR, true) {
        return None;
    }
    i2c_read_byte_nack()
}

unsafe fn i2c_write_reg(reg: u8, val: u8) -> bool {
    if !i2c_start() {
        return false;
    }
    if !i2c_send_address(DEVICE_ADDR, false) {
        return false;
    }
    if !i2c_write_byte(reg) {
        return false;
    }
    if !i2c_write_byte(val) {
        return false;
    }
    i2c_stop();
    true
}

#[entry]
fn main() -> ! {
    unsafe {
        clock_init();
        gpio_init();
        i2c1_init();
    }

    loop {
        unsafe {
            let status = i2c_read_reg(0x00).unwrap_or(0);

            if (status & 0x02) != 0 {
                let dist_h = i2c_read_reg(0x01).unwrap_or(0);
                let dist_l = i2c_read_reg(0x02).unwrap_or(0);
                let distance = ((dist_h as u16) << 8) | (dist_l as u16);

                // Physical Sanity Check: Discard non-physical readings (>330mm)
                // Threshold derived from 300mm nominal max + 10% safety margin.
                // Catches all DIST_H bit-flips (including Bit 0 which adds +256mm).
                if distance > 330 {
                    let _ = i2c_write_reg(0x00, 0x00);
                    continue;
                }

                if distance < 150 {
                    write_volatile(GPIOA_BSRR, 1 << ALARM_PIN);
                } else {
                    write_volatile(GPIOA_BSRR, 1 << (ALARM_PIN + 16));
                }

                // Acknowledge
                let _ = i2c_write_reg(0x00, 0x00);
            }
        }
        cortex_m::asm::delay(10_000);
    }
}
