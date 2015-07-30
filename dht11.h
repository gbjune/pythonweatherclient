
#define DHT11_PIN 7
#define DHT11_PINALTERNATE 27
#define DHT11_RETRY_COUNT 500

int read_dht11(int pin, int retry_count, int * temp, int * humidity);

