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
import gpio
import syslog
import socket
import configparser

import BMP180 as BMP180

MCP9808 = collections.namedtuple('MCP9808', 'DeviceID fd')
Measurement = collections.namedtuple('Measurement',
                                     'deviceid temperature pressure humidity uptime')

#globals

DHT11_FAILS = 0

def is_python3_5():
    if sys.version_info.major > 2:
        if sys.version_info.minor > 4:
            return True
    return False


def get_my_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("test.geirbjune.com", 443))
        return s.getsockname()[0]

def is_git_over_ssh():
    if (not is_python3_5()):
        return False
    url = subprocess.check_output(
        ["git", "config", "--get", "remote.origin.url"]).decode("utf-8")
    syslog.syslog("repo url: {}".format(url))
    return url.startswith('git')

def run_git_fetch(user):
    returncode = subprocess.call(['sudo',
                                  '-u', user,
                                  'git', 'fetch'],
                                 timeout=30)

    syslog.syslog("git fetch returned {}".format(returncode))
    return returncode == 0

def run_git_merge_fast_forward(user):
    returncode = subprocess.call(['sudo',
                               '-u', user,
                               'git', 'merge',
                               '--ff-only'], timeout=30)

    syslog.syslog("git merge returned {}".format(returncode))
    return returncode == 0

def get_git_rev():
    return subprocess.check_output(
        ["git", "describe", "--dirty", "--always", "--tags"]).decode("utf-8").strip()


def deactivate_mcp9808(device):
    wiringpi2.wiringPiI2CWriteReg16(device, 1, 0x100)


def activate_mcp9808(device):
    wiringpi2.wiringPiI2CWriteReg16(device, 1, 0x0)


def scan_mcp_9808():
    mylist = []
    for addr in range(0x18, 0x18 + 8):
        res = wiringpi2.wiringPiI2CSetup(addr)
        val = wiringpi2.wiringPiI2CReadReg16(res, 6)
        if val & 0xFF00 == 0x5400:
            activate_mcp9808(res)
            mylist.append(MCP9808(DeviceID=addr, fd=res))
        else:
            os.close(res)
    return mylist


def deviceid_mcp9808(deviceid):
    return "%s:02:%02d" % (get_mac_addr(), deviceid - 0x18)


def deviceid_bmp180():
    return "%s:05"%(get_mac_addr())


def deviceid_dht11():
    return "%s:01" %(get_mac_addr())

def scan_ds18b20():
    mylist = []
    for file_path in Path('/sys/bus/w1/devices/').glob('*/w1_slave'):
        mylist.append(file_path)
    return mylist


def deviceid_ds18b20():
    return "%s:03" % get_mac_addr()


def syslog_trace(trace):
    for line in trace.split('\n'):
        if len(line):
            syslog.syslog(line)


def get_mac_addr():
    addrfile = open("/sys/class/net/eth0/address", "r")
    mac = addrfile.readline().strip()
    addrfile.close()
    return mac.translate(mac.maketrans("abcdef", "ABCDEF"))


def dump_i2c_regs(mcp9808):
    for reg in range(1, 6):
        print("Value : {}".format(wiringpi2.wiringPiI2CReadReg16(mcp9808.fd, reg)))


def read_temperatures_mcp9808_i2c(mylist, mtime, resultlist):
    for mcp9808 in mylist:
        activate_mcp9808(mcp9808.fd)
        temp = wiringpi2.wiringPiI2CReadReg16(mcp9808.fd, 5)
        #check MCP9808 register defs for the below
        sign = (temp & 0x0010) == 0x0010
        hi8bit = (temp & 0x000F) << 4
        lo8bit = (temp & 0xFF00) >> 8
        temperature = (lo8bit / float(16)) + float(hi8bit)
        if sign:
            temperature = 0 - (256 - temperature)
        resultlist.append(Measurement(
            deviceid=deviceid_mcp9808(mcp9808.DeviceID),
            temperature=temperature,
            humidity=None,
            pressure=None,
            uptime=mtime))
        deactivate_mcp9808(mcp9808.fd)


def read_data_from_bmp180(bmp180, elevation, mtime, resultlist):
    try:
        temperature = bmp180.read_temperature()
        pressure = bmp180.read_sealevel_pressure(elevation) / 1000

        if (temperature < -40):
            syslog.syslog("BMP180 temperature out of range: {}".format(temperature))
            temperature = bmp180.read_temperature()

        if (pressure < 80):
            syslog.syslog("BMP180 pressure out of range: {}".format(pressure))
            pressure = bmp180.read_sealevel_pressure(elevation) / 1000

        if (temperature < -40):
            syslog.syslog("BMP180 temperature still out of range: {}".format(temperature))
            temperature = None

        if (pressure < 80):
            syslog.syslog("BMP180 pressure still out of range: {}".format(pressure))
            pressure = None

        resultlist.append(Measurement(
            deviceid=deviceid_bmp180(),
            temperature=temperature,
            humidity=None,
            pressure=pressure,
            uptime=mtime))

    except ValueError:
        syslog.syslog("Value error reading BMP180")

def read_temperatures_ds18b20_1wire(mylist, mtime, resultlist):
    try:
        for filename in mylist:
            file = filename.open("r")
            enabled_string = file.readline().strip()
            temperature_string = file.readline().strip()
            file.close()
            if "YES" in enabled_string:
                strings = temperature_string.split("=")
                try:
                    temperature = float(strings[1]) / float(1000)
                    resultlist.append(Measurement(
                        deviceid=deviceid_ds18b20(),
                        temperature=temperature,
                        humidity=None,
                        pressure=None,
                        uptime=mtime))
                except TypeError:
                    print("Error parsing temperature {} ".format(temperature_string))
            else:
                print("Not able to understand DS18B20")
    except FileNotFoundError:
        mylist = []
        syslog.syslog("Unable to open DS18B20, clearing list")

def read_temperatures_dht11_gpio(mtime, resultlist):
    global DHT11_FAILS
    if DHT11_FAILS < 5:
        value = gpio.read_dht11(27)
        if value['success'] == 1:
            resultlist.append(Measurement(deviceid=deviceid_dht11(),
                                          temperature=value['t'],
                                          humidity=value['h'],
                                          pressure=None,
                                          uptime=mtime))
            DHT11_FAILS = 0
        else:
            DHT11_FAILS += 1
            if DHT11_FAILS == 5:
                syslog.syslog("Too many failed DHT11 reads, giving up")


def create_post_data(measurelist, current_uptime, softwareversion):
    data = {}
    data["version"] = softwareversion
    data["uptime"] = current_uptime
    data["id"] = get_mac_addr()
    data["ip"] = get_my_ip()

    syslog.syslog("Posting data at uptime {} elem count: {} \n".format(
        current_uptime, len(measurelist)))

    if len(measurelist) > 0:
        data["data"] = []
        for measurement in measurelist:
            subelement = {}
            subelement['location'] = str(measurement.deviceid)

            if measurement.temperature is not None:
                subelement['temperature'] = str(measurement.temperature)

            subelement['uptime'] = str(measurement.uptime)

            if measurement.humidity is not None:
                subelement['humidity'] = str(measurement.humidity)

            if measurement.pressure is not None:
                subelement['pressure'] = str(measurement.pressure)
                

            data["data"].append(subelement)
    else:
        syslog.syslog("No data, just creating empty post to get uptime functionality")
    return data

def post_data_debug(data):
    baseurl = "https://test.geirbjune.com"
    initurl = "/weather/postJson.py"
    headers = {'Content-Type': 'text/plain'}

    req = requests.Request('POST',
                           baseurl + initurl,
                           headers=headers,
                           json=data)
    prepared = req.prepare()
    syslog_trace('{}\n{}\n{}\n\n{}'.format(
        '-----------START-----------',
        prepared.method + ' ' + prepared.url,
        '\n'.join('{}: {}'.format(k, v) for k, v in prepared.headers.items()),
        prepared.body,
    ))

def post_data(data, authenticate):
    try:
        baseurl = "https://test.geirbjune.com"
        initurl = "/weather/postJson.py"
        headers = {'Content-Type': 'text/plain'}

        resp = requests.post(baseurl + initurl,
                             headers=headers,
                             auth=authenticate,
                             verify=True,
                             allow_redirects=False,
                             json=data)

        if resp.is_redirect:
            resp = requests.post(baseurl + resp.headers['location'],
                                 headers=headers,
                                 auth=authenticate,
                                 verify=True,
                                 allow_redirects=False,
                                 json=data)

        if resp.status_code != 200:
            syslog.syslog("Response code: {}".format(resp.status_code))
            post_data_debug(data)
            return False

        return True

    except OSError:
        print("Connection error")
        syslog_trace(traceback.format_exc())
        return False


def wait_until_next_time(startedtime, time_between):
    timetosleep = time_between - (uptime() - startedtime)
    if timetosleep > 0:
        print("Sleeping {} seconds".format(int(timetosleep)))
        time.sleep(timetosleep)
    else:
        syslog.syslog("Time to wait negative, something is taking a lot of time")


def read_config_params(path):
    parser = configparser.ConfigParser()
    parser.read(path)
    localuser = parser.get('local', 'username', fallback='foo')
    username = parser.get('post', 'username', fallback='foo')
    password = parser.get('post', 'password', fallback='bar')
    time_between_readings = int(parser.get('post', 'time_between_readings', fallback=90))
    readings_between_posts = int(parser.get('post', 'readings_between_posts', fallback=10))

    elevation = int(parser.get('location', 'elevation', fallback=0))

    usedht11 = 1 == int(parser.get('advanced', 'dht11', fallback=1))

    userain = 1 == int(parser.get('advanced', 'rain', fallback=1))

    syslog.syslog("Starting with params: {} {} {} {} {}".format(time_between_readings, readings_between_posts, elevation, usedht11, userain))


    return (localuser,
            username,
            password,
            time_between_readings,
            readings_between_posts,
            elevation,
            usedht11,
            userain)

def main():

    syslog.openlog("Temperature")

    syslog.syslog("My IP: {}".format(get_my_ip()))

    path = "/home/geir/weatherconfig.ini"

    if (len(sys.argv) > 1):
        path = sys.argv[1]

    syslog.syslog("Config file path {}".format(path))

    (localuser,
     username,
     password,
     time_between_readings,
     num_readings_between_posts,
     elevation,
     usedht11,
     userain) = read_config_params(path)

    if (userain):
        gpio.initialize()
    else:
        syslog.syslog("Rain not enabled")

    git_rev = get_git_rev()

    is_ssh = is_git_over_ssh()

    syslog.syslog("Starting temperature logger {} {}".format(git_rev, is_ssh))

    authenticate = HTTPBasicAuth(username, password)
    requests.packages.urllib3.disable_warnings()

    wiringpi2.wiringPiSetup()

    # scanning this list gives us file descriptors.
    # Either close those or just scan once.
    # Scanning once for now

    mcp9808list = scan_mcp_9808()
    ds18b20list = scan_ds18b20()

    bmp180 = BMP180.BMP180()

    if (userain):
        gpio.setup_rain_sensor()
        gpio.setup_wind_sensor()

    syslog.syslog("Found: {} MCP 9808, {} DS18B20".format(
        len(mcp9808list), len(ds18b20list)))

    syslog.syslog("BMP 180 present: {}".format(bmp180.is_present()))

    print("Start loop")

    num_readings_before_posting = 1
    templist = []
    while True:
        try:
            i = 0
            while i < num_readings_before_posting:
                sys.stdout.flush()
                timebefore = int(uptime())

                if (bmp180.is_present()):
                    read_data_from_bmp180(bmp180, elevation, timebefore, templist)

                read_temperatures_mcp9808_i2c(mcp9808list, timebefore, templist)
                read_temperatures_ds18b20_1wire(ds18b20list, timebefore, templist)
                if (usedht11):
                    read_temperatures_dht11_gpio(timebefore, templist)
                
                if i < (num_readings_before_posting - 1):
                    wait_until_next_time(timebefore, time_between_readings)

                i += 1

            data = create_post_data(templist, timebefore, git_rev)

            if post_data(data, authenticate):
                # clear data if post returns success
                templist = []
                if num_readings_before_posting < num_readings_between_posts:
                    num_readings_before_posting += 1

                if (is_git_over_ssh()):
                    if (run_git_fetch(localuser)):
                        if (run_git_merge_fast_forward(localuser)):
                            if (git_rev == get_git_rev()):
                                syslog.syslog("No update applied")
                            else:
                                syslog.syslog("Updated to {}".format(get_git_rev()))
                                sys.exit(42)
            wait_until_next_time(timebefore, time_between_readings)
        except Exception:
            syslog_trace(traceback.format_exc())


if __name__ == '__main__':
    main()
