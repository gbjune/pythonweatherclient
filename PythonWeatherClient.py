#!/usr/bin/env python

import wiringpi2 as wiringpi2
import pprint
import json
import requests
from uptime import uptime
from requests.auth import HTTPDigestAuth
import time
import os
from pathlib import Path
import collections

#constants:
time_between_readings = 10

MCP9808 = collections.namedtuple('MCP9808', 'DeviceID fd')
Measurement = collections.namedtuple('Measurement', 'deviceid temperature uptime')

def scan_mcp_9808():
    list = []
    for x in range(0x18, 0x18 + 8):
        res = wiringpi2.wiringPiI2CSetup(x)
        val = wiringpi2.wiringPiI2CReadReg16(res, 6)
        if (val != -1):
            if (val & 0xFF00 == 0x5400):
                list.append(MCP9808(DeviceID=x, fd=res))
    return list

def deactivate_mcp9808(fd): 
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x100)

def activate_mcp9808(fd):
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x0)

def deviceid_mcp9808(deviceid):
    return "%s:02:%02d" % (get_mac_addr(), deviceid - 0x18)

def scan_ds18b20():
    list = []
    for file_path in Path('/sys/bus/w1/devices/').glob('*/w1_slave'):
        list.append(file_path)
    return list

def deviceid_ds18b20(deviceid):
    return "%s:04"%get_mac_addr()

def get_mac_addr():
    file = open("/sys/class/net/eth0/address", "r")
    mac = file.readline().strip()
    return mac.translate(mac.maketrans("abcdef", "ABCDEF"))

def read_temperatures_mcp9808(list, mtime, resultlist):
    for mcp9808 in list:
        activate_mcp9808(mcp9808.fd)
        temp = wiringpi2.wiringPiI2CReadReg16(mcp9808.fd, 5)
        #check MCP9808 register defs for the below
        sign = (temp & 0x0010) >> 5
        hi8bit = (temp & 0x000F) << 4
        lo8bit = (temp & 0xFF00) >> 8
        temperature = (lo8bit / float(16)) + float(hi8bit)
        if (sign == 1):
            temperature = 0 - flo
        resultlist.append(Measurement(deviceid = deviceid_mcp9808(mcp9808.DeviceID), 
                                      temperature = temperature, 
                                      uptime = mtime))
        deactivate_mcp9808(mcp9808.fd)

def read_temperatures_ds18b20(list, mtime, resultlist):
    for filename in list:
        file = filename.open("r")
        enabledStr = file.readline().strip()
        temperatureStr = file.readline().strip()
        if "YES" in enabledStr:
            strings = temperatureStr.split("=")
            try:
                temperature = float(strings[1]) / float(1000)
                resultlist.append(Measurement(deviceid = deviceid_ds18b20(filename), 
                                              temperature = temperature, 
                                              uptime = mtime))
            except TypeError:
                print ("Error parsing temperature {} ".format(temperatureStr))
            

# main starts here
wiringpi2.wiringPiSetup()


# scanning this list gives us file descriptors. Either close those or just scan once. Scanning 
# once for now
mcp9808list = scan_mcp_9808()

while True:
    ds18b20list = scan_ds18b20()
    timebefore = uptime()
    templist = []

    read_temperatures_mcp9808(mcp9808list, int(timebefore), templist)
    read_temperatures_ds18b20(ds18b20list, int(timebefore), templist)

    for (x) in templist:
        print("device: {} - temperature: {} uptime: {}".format(x.deviceid, x.temperature, x.uptime))
    
    elapsed_time = uptime() - timebefore

    time.sleep(time_between_readings - elapsed_time)
