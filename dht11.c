#include <wiringPi.h>
#include <stdint.h>
#include <ctype.h>
#include <syslog.h>
#include <stdio.h>

#define MAX_TIME 85
#define LOG_ID "DHT_11"

int dht11_read_val(int pin, int * temp, int * humidity)
{
  uint8_t lststate=HIGH;
  uint8_t counter=0;
  uint8_t j=0,i;
  int dht11_val[5] = {0,0,0,0,0};

  pinMode(pin,OUTPUT);
  digitalWrite(pin,LOW);
  delay(18);
  digitalWrite(pin,HIGH);
  delayMicroseconds(40);
  pullUpDnControl(pin, PUD_UP);
  pinMode(pin,INPUT);
  for(i=0;i<MAX_TIME;i++)
    {
      counter=0;
      while(digitalRead(pin)==lststate)
	{
	  counter++;
	  delayMicroseconds(1);
	  if(counter==255)
	    break;
	}
      lststate=digitalRead(pin);
      if(counter==255)
	break;
      // top 3 transistions are ignored
      if((i>=4)&&(i%2==0)){
	dht11_val[j/8]<<=1;
	if(counter>16)
	  dht11_val[j/8]|=1;
	  j++;
      }
    }
  // verify checksum
  int checksum = (dht11_val[0] + dht11_val[1] + dht11_val[2] + dht11_val[3]) & 0xff;
  if ((j >= 40) && (checksum == dht11_val[4])) {
      *temp     = dht11_val[2];
      *humidity = dht11_val[0];
      return 1;
   } else {
     return 0;
   }
}

int read_dht11(int pin, int retry_count, int * temp, int * humid) {
  int j = 0;
  while (!dht11_read_val(pin, temp, humid) && j < retry_count) {
    j++;
    delay(50);
  }
  if (j == retry_count) {
    syslog(LOG_NOTICE, "%s: no data received", LOG_ID);
  }
  return j != retry_count;
}
