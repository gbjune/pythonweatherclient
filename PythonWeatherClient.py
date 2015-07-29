#!/usr/bin/python3

import wiringpi2 as wiringpi2
import pprint
import simplejson
import requests
from uptime import uptime
from requests.auth import HTTPBasicAuth
import time
import os
from pathlib import Path
import collections
import subprocess
import sys

def get_git_rev(): 
    return subprocess.check_output(
        ["git", "describe", "--always", "--tags"]).strip()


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
    return "%s:03" % get_mac_addr()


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
            temperature = 0 - temperature
        resultlist.append(Measurement(
            deviceid=deviceid_mcp9808(mcp9808.DeviceID),
            temperature=temperature,
            humidity=None,
            uptime=mtime))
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
                resultlist.append(Measurement(
                    deviceid=deviceid_ds18b20(filename),
                    temperature=temperature,
                    humidity=None,
                    uptime=mtime))
            except TypeError:
                print ("Error parsing temperature {} ".format(temperatureStr))


def create_json_data(measurelist, uptime, softwareversion):
    data = {} 
    data["version"] = softwareversion.decode(encoding='UTF-8')
    data["uptime"] = uptime
    data["id"] = get_mac_addr()

    data["data"] = []
    for measurement in measurelist:
        if (measurement.humidity is None):
            data["data"].append({"location" : str(measurement.deviceid), 
                                 "temperature" : str(measurement.temperature),
                                 "uptime" : str(measurement.uptime)})
        else:
            data["data"].append({"location" : measurement.deviceid, 
                                 "temperature" : measurement.temperature,
                                 "humidity" : measurement.humidity,
                                 "uptime" : measurement.uptime})
    return data

def post_data(data):
    url = "https://www.geirbjune.com/~geirbjun/weather/postJson.py"
    headers = {'Content-Type': 'text/plain' }
    jsondata = { 'data', simplejson.dumps(data) }

    r = requests.Request('POST', 
                         url,
                         headers = headers,
                         auth = authenticate,
                         json = data)

    r2 = r.prepare()

    print("Headers: {}".format(r2.headers))
    print("Data: {} ".format(r2.body))
    
    resp = requests.Session().send(r2, verify=False)

    resp.raise_for_status()

    print("Response: {} ".format(resp.headers))

    print("returned data: {} ".format(resp.text))
    print("url: {}".format(resp.url))
    for hist in resp.history:
        print("History: {} ".format(hist.url))

   
def wait_until_next_time(startedtime):
    timetosleep = time_between_readings - (uptime() - startedtime)
    print ("Sleeping: {}".format(timetosleep))
    time.sleep(timetosleep)

# main starts here


#constants:
time_between_readings = 90
num_readings_before_posting = 10 

MCP9808 = collections.namedtuple('MCP9808', 'DeviceID fd')
Measurement = collections.namedtuple('Measurement',
                                     'deviceid temperature humidity uptime')

authenticate = HTTPBasicAuth(sys.argv[1],sys.argv[2])
requests.packages.urllib3.disable_warnings()
#urllib3.disable_warnings()

wiringpi2.wiringPiSetup()

# scanning this list gives us file descriptors.
# Either close those or just scan once.
# Scanning once for now

mcp9808list = scan_mcp_9808()

while True:
    i = 0
    templist = []
    while i < num_readings_before_posting:

        ds18b20list = scan_ds18b20()
        timebefore = uptime()

        read_temperatures_mcp9808(mcp9808list, int(timebefore), templist)
        read_temperatures_ds18b20(ds18b20list, int(timebefore), templist)

        if (i < (num_readings_before_posting - 1)):
            wait_until_next_time(timebefore)
        i = i + 1

    print("Now done enough readings, time to post")

    json_data = create_json_data(templist, int(uptime()), get_git_rev())

    post_data(json_data)

    templist = []

    wait_until_next_time(timebefore)
