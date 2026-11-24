---
type: project
title: BuoyGrid - A Low-Cost Wave Buoy
start_date: 2026-05-01
end_date: Present
---

# BuoyGrid
This was the first project assigned to me at [Cummins Cederberg](../main.md). It was quite different from my experience thus far because it dealt with hardware alongside software.

Essentially, I was told that the company spent a lot of money (up to $10,000 sometimes) on instrumentation that could measure metrics about waves. Because of this high cost, the company wanted to investigate whether they could develop their own wave buoy to provide the same data at a much lower cost.

It was based on existing open-source implementations such as (OpenMetBuoy)[https://openmetbuoy-arctic.com/omb.html] but aimed to add adjustments that would make it more modular and easier to build.

The first few months (May-July) of the project consisted of me:
- Learning about sensor drift, Kalman filters, and preprocessing
- Experimenting with embedded systems development in C++ with a Raspberry Pi Pico
- Building out circuits with simulation software and physically on a breadboard
- Communication protocols like I2C and UART for reading and processing sensor data

I then spent around 1 month during the school-year (November) finishing the initial prototype which we deployed in a tidally influenced river located around St. Augustine. Finishing up the prototype involved the following:
- Finalizing a electronic circuit and assembling it on a breadboard (I soldered)
- Calibrating and validating sensor data to measure error in the utilized sensor (compared ISM3303DHCX and MPU9250)
- Created power management system that is able to effectively handle switching between three independent energy sources (solar, usb, and 18650 lithium-ion cells)
- Postprocessed the 2,520,000+ individual datapoints we got from deploying the buoy for 7 hours, recording 6-axis data at 100hz

