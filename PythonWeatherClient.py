#!/usr/bin/env python3

import wiringpi2 as wiringpi2
import requests
from uptime import uptime
from requests.auth import HTTPBasicAuth
import time
import traceback
from pathlib import Path
import collections
import subprocess
import sys
import os
import dht11

#constants:
time_between_readings = 90
    
MCP9808 = collections.namedtuple('MCP9808', 'DeviceID fd')
Measurement = collections.namedtuple('Measurement',
                                         'deviceid temperature humidity uptime')

def get_git_rev():
    return subprocess.check_output(
        ["git", "describe", "--always", "--tags"]).strip()


def deactivate_mcp9808(fd):
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x100)


def activate_mcp9808(fd):
    wiringpi2.wiringPiI2CWriteReg16(fd, 1, 0x0)


def scan_mcp_9808():
    list = []
    for x in range(0x18, 0x18 + 8):
        res = wiringpi2.wiringPiI2CSetup(x)
        val = wiringpi2.wiringPiI2CReadReg16(res, 6)
        if (val != -1):
            print("Val = {}".format(val))
            if (val & 0xFF00 == 0x5400):
                activate_mcp9808(res)
                list.append(MCP9808(DeviceID=x, fd=res))
        else:
            os.close(res)
    return list


def deviceid_mcp9808(deviceid):
    return "%s:02:%02d" % (get_mac_addr(), deviceid - 0x18)


def deviceid_dht11():
    return "%s:01" %(get_mac_addr())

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
    file.close()
    return mac.translate(mac.maketrans("abcdef", "ABCDEF"))

def dump_i2c_regs(mcp9808):
    for y in range(1,6):
        print("Value : {}".format(wiringpi2.wiringPiI2CReadReg16(mcp9808.fd, y)))    


def read_temperatures_mcp9808_i2c(list, mtime, resultlist):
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
        if (temperature == 0.0):
            dump_i2c_regs(mcp9808)
        resultlist.append(Measurement(
            deviceid=deviceid_mcp9808(mcp9808.DeviceID),
            temperature=temperature,
            humidity=None,
            uptime=mtime))
        deactivate_mcp9808(mcp9808.fd)


def read_temperatures_ds18b20_1wire(list, mtime, resultlist):
    for filename in list:
        file = filename.open("r")
        enabledStr = file.readline().strip()
        temperatureStr = file.readline().strip()
        file.close()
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
        else:
            print("Not enabled DS18B20")
                
def read_temperatures_dht11_gpio(mtime, resultlist):
    value = dht11.read(27)
    if (value['success'] == 1):
        resultlist.append(Measurement(deviceid = deviceid_dht11(),
                                      temperature = value['t'],
                                      humidity = value['h'],
                                      uptime = mtime))
    else:
        print("No dht11 result found")


def create_post_data(measurelist, uptime, softwareversion):
    data = {}
    data["version"] = softwareversion.decode(encoding='UTF-8')
    data["uptime"] = uptime
    data["id"] = get_mac_addr()

    print ("Posting data at uptime {}\n".format(uptime))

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

def post_data(data, authenticate):
    try:
        baseurl = "https://www.geirbjune.com/"
        initurl = "/weather/postJson.py"
        headers = {'Content-Type': 'text/plain' }
        
        resp = requests.post(baseurl + initurl,
                             headers = headers,
                             auth = authenticate,
                             verify = False,
                             allow_redirects = False,
                             json = data)
        
        if (resp.is_redirect):
            resp = requests.post(baseurl + resp.headers['location'],
                                 headers = headers,
                                 auth = authenticate,
                                 verify = False,
                                 allow_redirects = False,
                                 json = data)

        print("Response code: {}".format(resp.status_code))
        if (resp.status_code != 200):
            print("Data {}".format(data))
        return resp.status_code == 200
    except OSError:
        print("Connection error")
        return False
   
def wait_until_next_time(startedtime):
    timetosleep = time_between_readings - (uptime() - startedtime)
    if (timetosleep > 0):
        print ("Sleeping: {}".format(timetosleep))
        time.sleep(timetosleep)
    else:
        print("Warning: negative time to sleep, something took a long time")


def main():

    git_rev = get_git_rev()

    if (len(sys.argv) > 1):
        username = sys.argv[1]
        password = sys.argv[2]
    else:
        username = 'foo'
        password = 'bar'

    authenticate = HTTPBasicAuth(username, password)
    requests.packages.urllib3.disable_warnings()
        
    wiringpi2.wiringPiSetup()

    # scanning this list gives us file descriptors.
    # Either close those or just scan once.
    # Scanning once for now
    
    mcp9808list = scan_mcp_9808()

    num_readings_before_posting = 1

    templist = []
    while True:
        try:
            i = 0
            while i < num_readings_before_posting:
                sys.stdout.flush()
                ds18b20list = scan_ds18b20()
                timebefore = int(uptime())

                read_temperatures_mcp9808_i2c(mcp9808list, timebefore, templist)
                read_temperatures_ds18b20_1wire(ds18b20list, timebefore, templist)
                read_temperatures_dht11_gpio(timebefore, templist)

                if (i < (num_readings_before_posting - 1)):
                    wait_until_next_time(timebefore)
                
                i = i + 1

            data = create_post_data(templist, timebefore, git_rev)

            success = post_data(data, authenticate)

            if (success):
                # clear data if post returns success
                templist = []
                if (num_readings_before_posting < 10):
                    num_readings_before_posting = num_readings_before_posting + 1

            wait_until_next_time(timebefore)
        except Exception: 
            print(traceback.format_exc())





if __name__ == '__main__':
    main();
