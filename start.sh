#!/bin/sh

DIR=$(dirname $(readlink -f $0))
cd $DIR

. venv/bin/activate

./PythonWeatherClient.py $1
retval=$?

while [ $retval -eq 42 ]; do
    ./PythonWeatherClient.py $1
    retval=$?
done
