#!/usr/bin/env python

import wiringpi2 as wiringpi2
import pprint
import json
import requests
from uptime import uptime
from requests.auth import HTTPDigestAuth
import time

#constants:
time_between_readings = 10

def scan_mcp_9808():
    list = []
    for x in range(0x18, 0x18 + 8):
        res = wiringpi2.wiringPiI2CSetup(x)
        val = wiringpi2.wiringPiI2CReadReg16(res, 6)
        if (val != -1):
            if (val & 0xFF00 == 0x5400):
                print("Found one, {}".format(hex(x)))
                list.append({x,res})
    return list

def deactivate_mcp9808(fd): 
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x100)

def activate_mcp9808(fd):
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x0)

def read_temperatures(list):
    retval = []
    for (deviceid, fd) in list:
        activate_mcp9808(fd)
        temp = wiringpi2.wiringPiI2CReadReg16(fd, 5)
        #check MCP9808 register defs for the below
        sign = (temp & 0x0010) >> 5
        hi8bit = (temp & 0x000F) << 4
        lo8bit = (temp & 0xFF00) >> 8
        temperature = (lo8bit / float(16)) + float(hi8bit)
        if (sign == 1):
            temperature = 0 - flo
        retval.append({'device' : deviceid, 'temperature' : temperature, 'uptime' : int(uptime())})
        deactivate_mcp9808(fd)
    return retval
        


wiringpi2.wiringPiSetup()


list = scan_mcp_9808()
while True:
    timebefore = uptime()
    templist = read_temperatures(list)

    for (x) in templist:
        print("Temperature: {} uptime: {}".format(x['temperature'], x['uptime']))
    
    elapsed_time = uptime() - timebefore

    time.sleep(time_between_readings - elapsed_time)
