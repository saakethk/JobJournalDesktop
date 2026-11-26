---
type: project
title: BuoyGrid - A Low-Cost Wave Buoy
start_date: 2026-05-01
end_date: Present
---

# BuoyGrid
Assigned as my first project at [Cummins Cederberg](../main.md), BuoyGrid marked my first foray into combining hardware and embedded systems with software engineering.

Commercial wave-measurement instrumentation can cost up to $10,000, so the company tasked me with investigating a low-cost, modular alternative. Building on open-source designs like [OpenMetBuoy](https://openmetbuoy-arctic.com/omb.html), I designed a custom prototype focused on modularity and ease of assembly.

### R&D Phase (May–July)
- Studied sensor drift, Kalman filtering, and signal preprocessing techniques.
- Wrote embedded C++ firmware on a Raspberry Pi Pico.
- Designed and tested circuits in simulation software and on physical breadboards.
- Interfaced with sensors over I2C and UART protocols.

### Field Prototype & Deployment (November)
Completed and deployed the initial prototype in a tidally influenced river near St. Augustine:
- Finalized the circuit schematic and soldered the hardware assembly.
- Calibrated and benchmarked IMU sensors (comparing the ISM3303DHCX and MPU9250) to quantify measurement error.
- Built a power management system capable of switching seamlessly across three independent sources: solar, USB, and 18650 lithium-ion cells.
- Post-processed 2,520,000+ data points collected over a 7-hour deployment recording 6-axis motion at 100 Hz.

