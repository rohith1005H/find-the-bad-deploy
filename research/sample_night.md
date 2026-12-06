# sample night: find the bad deploy

this is a tiny hand made night of fake store logs for the find the bad deploy task, 104 lines instead of about 200k. it runs from the evening of december 2 into the early hours of december 3, 2026, utc. gateway lines are stamped when the gateway finished answering, rotated files are gzipped and shown unpacked, and older lines sit in higher numbered files. files with nothing of interest are left out, and auth and cart only log problems.

## the log files

### `logs/gateway/gw-01.log.2.gz`  (gzipped, shown unpacked)

```
49.205.112.73 - - [2026-12-02T22:41:17.205Z] "POST /api/v1/checkout HTTP/1.1" 200 512 "https://shop.example.in/cart" "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36" rid=3b9e04c7a1d2f856 rt=0.464 urt=0.248 up=10.0.2.11:8080
45.148.10.172 - - [2026-12-02T23:02:44.517Z] "GET /.env HTTP/1.1" 404 153 "-" "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0" rid=6a1f0e8d3c2b7945 rt=0.000 urt=- up=-
```

### `logs/gateway/gw-01.log.1.gz`  (gzipped, shown unpacked)

```
157.48.21.9 - - [2026-12-03T02:09:37.482Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)" rid=e41d8a0c7b6f2935 rt=2.514 urt=2.508 up=10.0.2.11:8080
157.48.21.9 - - [2026-12-03T02:09:49.219Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)" rid=e41d8a0c7b6f2935 rt=2.514 urt=2.508 up=10.0.2.11:8080
223.187.40.66 - - [2026-12-03T02:10:53.734Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.0 (Android 13; RMX3511)" rid=5f08c3e9d2a17b64 rt=2.514 urt=2.507 up=10.0.2.11:8080
117.99.203.18 - - [2026-12-03T02:11:20.715Z] "POST /api/v1/checkout HTTP/1.1" 402 143 "https://shop.example.in/cart" "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36" rid=9c6be7215a40f3d8 rt=1.665 urt=1.659 up=10.0.2.11:8080
49.37.150.201 - - [2026-12-03T02:11:52.484Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=0d7a5e3b8c19f642 rt=2.514 urt=2.508 up=10.0.2.11:8080
49.37.150.201 - - [2026-12-03T02:11:59.824Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=0d7a5e3b8c19f642 rt=2.514 urt=2.507 up=10.0.2.11:8080
```

### `logs/gateway/gw-01.log`

```
152.58.97.30 - - [2026-12-03T02:13:32.603Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=71e9b4d2c05a8f36 rt=2.513 urt=2.507 up=10.0.2.11:8080
27.63.241.115 - - [2026-12-03T02:14:22.073Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "https://shop.example.in/cart" "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36" rid=b25c8f17e9d304a6 rt=2.513 urt=2.508 up=10.0.2.11:8080
27.63.241.115 - - [2026-12-03T02:14:30.384Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "https://shop.example.in/cart" "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36" rid=b25c8f17e9d304a6 rt=2.514 urt=2.508 up=10.0.2.11:8080
```

### `logs/gateway/gw-02.log`

```
106.51.88.140 - - [2026-12-03T02:05:05.181Z] "POST /api/v1/checkout HTTP/1.1" 200 508 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=a7c2190fe4b85d31 rt=0.279 urt=0.275 up=10.0.2.11:8080
157.48.21.9 - - [2026-12-03T02:06:23.926Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)" rid=e41d8a0c7b6f2935 rt=2.514 urt=2.508 up=10.0.2.11:8080
223.187.40.66 - - [2026-12-03T02:07:52.765Z] "POST /api/v1/checkout HTTP/1.1" 200 521 "-" "ShopApp/7.4.0 (Android 13; RMX3511)" rid=5f08c3e9d2a17b64 rt=2.125 urt=2.119 up=10.0.2.11:8080
194.26.29.113 - - [2026-12-03T02:09:44.880Z] "GET /wp-login.php HTTP/1.1" 404 153 "-" "python-requests/2.31.0" rid=d09c4b7e2a6f1853 rt=0.000 urt=- up=-
152.58.97.30 - - [2026-12-03T02:10:31.084Z] "POST /api/v1/checkout HTTP/1.1" 200 515 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=71e9b4d2c05a8f36 rt=1.754 urt=1.747 up=10.0.2.11:8080
106.195.6.48 - - [2026-12-03T02:11:55.492Z] "POST /api/v1/checkout HTTP/1.1" 402 143 "-" "ShopApp/7.4.0 (Android 13; RMX3511)" rid=48ad03f6b7e1c529 rt=1.892 urt=1.886 up=10.0.2.11:8080
183.82.159.207 - - [2026-12-03T02:13:05.932Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=f6031e9a4c7d58b2 rt=2.512 urt=2.508 up=10.0.2.11:8080
122.161.74.12 - - [2026-12-03T02:20:07.287Z] "POST /api/v1/checkout HTTP/1.1" 200 509 "-" "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)" rid=2e7b5d94a8c6f103 rt=0.447 urt=0.258 up=10.0.2.11:8080
```

### `logs/auth/auth-01.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T22:41:16.956Z","level":"warn","service":"auth","host":"auth-01","pid":41760,"logger":"token.cache","msg":"token cache read timed out, verified against db","rid":"3b9e04c7a1d2f856","attempt":1,"op":"POST /v1/verify","status":200,"dur_ms":214.6,"err":"cache read timed out after 150ms","error_code":"TOKEN_CACHE_TIMEOUT"}
```

### `logs/auth/auth-01.log`

```
{"time":"2026-12-03T02:23:14.028Z","level":"warn","service":"auth","host":"auth-01","pid":41760,"logger":"token.cache","msg":"token cache read timed out, verified against db","rid":"2e7b5d94a8c6f103","attempt":1,"op":"POST /v1/verify","status":200,"dur_ms":188.2,"err":"cache read timed out after 150ms","error_code":"TOKEN_CACHE_TIMEOUT"}
```

### `logs/cart/cart-01.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T22:40:55.006Z","level":"info","service":"cart","host":"cart-01","pid":6152,"logger":"health","msg":"heartbeat","uptime_s":91032,"inflight":3,"pool_active":4,"pool_idle":16}
```

### `logs/cart/cart-01.log`

```
{"time":"2026-12-03T02:09:30.925Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"e41d8a0c7b6f2935","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2506.8,"peer":"payments-01:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:09:37.480Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"e41d8a0c7b6f2935","attempt":2,"op":"POST /v1/checkout","status":504,"dur_ms":2506.3,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:09:49.217Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"e41d8a0c7b6f2935","attempt":3,"op":"POST /v1/checkout","status":504,"dur_ms":2506.5,"peer":"payments-01:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:10:53.732Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"5f08c3e9d2a17b64","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2505.1,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:11:52.482Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"0d7a5e3b8c19f642","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2506.5,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:11:59.823Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"0d7a5e3b8c19f642","attempt":2,"op":"POST /v1/checkout","status":504,"dur_ms":2505.8,"peer":"payments-01:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:13:32.602Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"71e9b4d2c05a8f36","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2505.8,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:14:22.071Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"b25c8f17e9d304a6","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2506.7,"peer":"payments-01:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:14:30.382Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"b25c8f17e9d304a6","attempt":2,"op":"POST /v1/checkout","status":504,"dur_ms":2506.3,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:16:12.930Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"f6031e9a4c7d58b2","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2506.0,"peer":"payments-02:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
```

### `logs/payments/payments-01.log.2.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T22:14:02.198Z","level":"info","service":"payments","host":"payments-01","pid":28411,"logger":"main","msg":"received SIGTERM, draining 0 inflight requests"}
{"time":"2026-12-02T22:14:03.610Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"main","msg":"starting payments","version":"2.14.2","commit":"a41c9e0"}
{"time":"2026-12-02T22:14:04.818Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-02T22:14:06.849Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-02T22:41:17.197Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"http","msg":"charge captured","rid":"3b9e04c7a1d2f856","attempt":1,"op":"POST /charge","status":200,"dur_ms":233.8}
```

### `logs/payments/payments-01.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-03T02:05:41.003Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"health","msg":"heartbeat","uptime_s":13897,"inflight":1,"pool_active":2,"pool_idle":18}
{"time":"2026-12-03T02:06:38.204Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"main","msg":"received SIGTERM, draining 1 inflight requests"}
{"time":"2026-12-03T02:06:40.341Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"main","msg":"starting payments","version":"2.15.0","commit":"e7d0b35"}
{"time":"2026-12-03T02:06:41.872Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-03T02:06:43.756Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:07:10.952Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"health","msg":"heartbeat","uptime_s":30,"inflight":1,"pool_active":6,"pool_idle":14}
{"time":"2026-12-03T02:08:10.951Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"health","msg":"heartbeat","uptime_s":90,"inflight":3,"pool_active":13,"pool_idle":7}
{"time":"2026-12-03T02:08:12.172Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge captured","rid":"a7c2190fe4b85d31","attempt":1,"op":"POST /charge","status":200,"dur_ms":261.4}
```

### `logs/payments/payments-01.log`

```
{"time":"2026-12-03T02:09:10.953Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"health","msg":"heartbeat","uptime_s":150,"inflight":7,"pool_active":20,"pool_idle":0}
{"time":"2026-12-03T02:09:30.925Z","level":"error","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"could not get a db connection","rid":"e41d8a0c7b6f2935","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.2,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:09:49.217Z","level":"error","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"could not get a db connection","rid":"e41d8a0c7b6f2935","attempt":3,"op":"POST /charge","status":503,"dur_ms":2500.4,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:10:59.756Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge captured","rid":"5f08c3e9d2a17b64","attempt":2,"op":"POST /charge","status":200,"dur_ms":2104.7}
{"time":"2026-12-03T02:11:20.712Z","level":"warn","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge declined by issuer","rid":"9c6be7215a40f3d8","attempt":1,"op":"POST /charge","status":402,"dur_ms":1650.2,"err":"issuer response 51 insufficient_funds","error_code":"CARD_DECLINED"}
{"time":"2026-12-03T02:11:59.823Z","level":"error","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"could not get a db connection","rid":"0d7a5e3b8c19f642","attempt":2,"op":"POST /charge","status":503,"dur_ms":2500.4,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:13:38.077Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge captured","rid":"71e9b4d2c05a8f36","attempt":2,"op":"POST /charge","status":200,"dur_ms":1733.9}
{"time":"2026-12-03T02:14:22.072Z","level":"error","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"could not get a db connection","rid":"b25c8f17e9d304a6","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.5,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:19:48.330Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"main","msg":"received SIGTERM, draining 9 inflight requests"}
{"time":"2026-12-03T02:19:51.591Z","level":"info","service":"payments","host":"payments-01","pid":30122,"logger":"main","msg":"starting payments","version":"2.14.2","commit":"a41c9e0"}
{"time":"2026-12-03T02:19:52.935Z","level":"info","service":"payments","host":"payments-01","pid":30122,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-03T02:19:55.142Z","level":"info","service":"payments","host":"payments-01","pid":30122,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:21:52.010Z","level":"info","service":"payments","host":"payments-01","pid":30122,"logger":"health","msg":"heartbeat","uptime_s":120,"inflight":1,"pool_active":2,"pool_idle":18}
```

### `logs/payments/payments-02.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T22:14:31.644Z","level":"info","service":"payments","host":"payments-02","pid":9233,"logger":"main","msg":"received SIGTERM, draining 0 inflight requests"}
{"time":"2026-12-02T22:14:33.517Z","level":"info","service":"payments","host":"payments-02","pid":9781,"logger":"main","msg":"starting payments","version":"2.14.2","commit":"a41c9e0"}
{"time":"2026-12-02T22:14:34.494Z","level":"info","service":"payments","host":"payments-02","pid":9781,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-02T22:14:37.158Z","level":"info","service":"payments","host":"payments-02","pid":9781,"logger":"http","msg":"listening on :8080"}
```

### `logs/payments/payments-02.log`

```
{"time":"2026-12-03T02:07:02.517Z","level":"info","service":"payments","host":"payments-02","pid":9781,"logger":"main","msg":"received SIGTERM, draining 0 inflight requests"}
{"time":"2026-12-03T02:07:04.176Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"main","msg":"starting payments","version":"2.15.0","commit":"e7d0b35"}
{"time":"2026-12-03T02:07:05.278Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-03T02:07:07.696Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:07:31.804Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"health","msg":"heartbeat","uptime_s":27,"inflight":2,"pool_active":7,"pool_idle":13}
{"time":"2026-12-03T02:08:31.806Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"health","msg":"heartbeat","uptime_s":87,"inflight":5,"pool_active":15,"pool_idle":5}
{"time":"2026-12-03T02:09:31.803Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"health","msg":"heartbeat","uptime_s":147,"inflight":8,"pool_active":20,"pool_idle":0}
{"time":"2026-12-03T02:09:37.481Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"e41d8a0c7b6f2935","attempt":2,"op":"POST /charge","status":503,"dur_ms":2500.2,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:10:53.732Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"5f08c3e9d2a17b64","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.5,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:11:52.483Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"0d7a5e3b8c19f642","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.3,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:13:32.602Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"71e9b4d2c05a8f36","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.2,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:14:30.383Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"b25c8f17e9d304a6","attempt":2,"op":"POST /charge","status":503,"dur_ms":2500.5,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:15:02.489Z","level":"warn","service":"payments","host":"payments-02","pid":10346,"logger":"http","msg":"charge declined by issuer","rid":"48ad03f6b7e1c529","attempt":1,"op":"POST /charge","status":402,"dur_ms":1877.3,"err":"issuer response 05 do_not_honor","error_code":"CARD_DECLINED"}
{"time":"2026-12-03T02:16:12.931Z","level":"error","service":"payments","host":"payments-02","pid":10346,"logger":"db.pool","msg":"could not get a db connection","rid":"f6031e9a4c7d58b2","attempt":1,"op":"POST /charge","status":503,"dur_ms":2500.8,"err":"caller deadline reached while waiting for a connection (max=20)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-12-03T02:20:15.702Z","level":"info","service":"payments","host":"payments-02","pid":10346,"logger":"main","msg":"received SIGTERM, draining 11 inflight requests"}
{"time":"2026-12-03T02:20:19.190Z","level":"info","service":"payments","host":"payments-02","pid":10915,"logger":"main","msg":"starting payments","version":"2.14.2","commit":"a41c9e0"}
{"time":"2026-12-03T02:20:20.616Z","level":"info","service":"payments","host":"payments-02","pid":10915,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-03T02:20:22.375Z","level":"info","service":"payments","host":"payments-02","pid":10915,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:23:14.281Z","level":"info","service":"payments","host":"payments-02","pid":10915,"logger":"http","msg":"charge captured","rid":"2e7b5d94a8c6f103","attempt":1,"op":"POST /charge","status":200,"dur_ms":244.5}
```

### `logs/notify/notify-01.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T22:41:17.202Z","level":"info","service":"notify","host":"notify-01","pid":22047,"logger":"http","msg":"receipt queued","rid":"3b9e04c7a1d2f856","attempt":1,"op":"POST /v1/receipts","status":202,"dur_ms":4.2}
{"time":"2026-12-02T22:41:27.230Z","level":"warn","service":"notify","host":"notify-01","pid":22047,"logger":"smtp","msg":"smtp relay slow, will retry in 30s","rid":"3b9e04c7a1d2f856","attempt":1,"op":"SMTP DATA","status":451,"dur_ms":10002.7,"peer":"smtp-relay-01:587","err":"no reply to DATA within 10s","error_code":"SMTP_SLOW"}
```

### `logs/notify/notify-01.log`

```
{"time":"2026-12-03T02:08:12.179Z","level":"info","service":"notify","host":"notify-01","pid":22047,"logger":"http","msg":"receipt queued","rid":"a7c2190fe4b85d31","attempt":1,"op":"POST /v1/receipts","status":202,"dur_ms":4.5}
{"time":"2026-12-03T02:10:59.763Z","level":"info","service":"notify","host":"notify-01","pid":22047,"logger":"http","msg":"receipt queued","rid":"5f08c3e9d2a17b64","attempt":2,"op":"POST /v1/receipts","status":202,"dur_ms":4.9}
{"time":"2026-12-03T02:13:38.082Z","level":"info","service":"notify","host":"notify-01","pid":22047,"logger":"http","msg":"receipt queued","rid":"71e9b4d2c05a8f36","attempt":2,"op":"POST /v1/receipts","status":202,"dur_ms":3.3}
{"time":"2026-12-03T02:23:14.285Z","level":"info","service":"notify","host":"notify-01","pid":22047,"logger":"http","msg":"receipt queued","rid":"2e7b5d94a8c6f103","attempt":1,"op":"POST /v1/receipts","status":202,"dur_ms":2.5}
```

### `logs/search/search-01.log.1.gz`  (gzipped, shown unpacked)

```
{"time":"2026-12-02T23:30:12.441Z","level":"info","service":"search","host":"search-01","pid":14388,"logger":"index","msg":"nightly index refresh done, 12 shards, 1840233 docs"}
```

### `logs/search/search-01.log`

```
{"time":"2026-12-03T02:05:28.114Z","level":"info","service":"search","host":"search-01","pid":14388,"logger":"main","msg":"received SIGTERM, shutting down"}
{"time":"2026-12-03T02:05:30.902Z","level":"info","service":"search","host":"search-01","pid":15012,"logger":"main","msg":"starting search","version":"5.8.0","commit":"3fb18c2"}
{"time":"2026-12-03T02:05:32.311Z","level":"info","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"opening 12 index shards, warmup in background"}
{"time":"2026-12-03T02:05:34.870Z","level":"info","service":"search","host":"search-01","pid":15012,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:05:39.512Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"shard 1/12 cold, serving from disk","err":"shard 1 not loaded into memory yet","error_code":"SHARD_COLD"}
{"time":"2026-12-03T02:05:48.040Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"cache","msg":"query cache empty after restart, miss rate 1.00","err":"miss rate 1.00 over limit 0.50","error_code":"CACHE_MISS_HIGH"}
{"time":"2026-12-03T02:06:01.776Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"shard 4/12 cold, serving from disk","err":"shard 4 not loaded into memory yet","error_code":"SHARD_COLD"}
{"time":"2026-12-03T02:06:17.205Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"warmup slow: 3/12 shards warm after 46s","err":"behind warmup schedule","error_code":"WARMUP_SLOW"}
{"time":"2026-12-03T02:06:32.938Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"cache","msg":"query cache miss rate 0.91 above 0.50","err":"miss rate 0.91 over limit 0.50","error_code":"CACHE_MISS_HIGH"}
{"time":"2026-12-03T02:06:56.117Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"shard 9/12 cold, serving from disk","err":"shard 9 not loaded into memory yet","error_code":"SHARD_COLD"}
{"time":"2026-12-03T02:07:03.402Z","level":"error","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"replica sync failed for shard 9, retrying in 30s","err":"read tcp 10.0.4.21:41822->10.0.4.30:9300: i/o timeout","error_code":"INDEX_SYNC_FAILED"}
{"time":"2026-12-03T02:07:18.650Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"warmup slow: 6/12 shards warm after 107s","err":"behind warmup schedule","error_code":"WARMUP_SLOW"}
{"time":"2026-12-03T02:07:45.304Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"cache","msg":"query cache miss rate 0.74 above 0.50","err":"miss rate 0.74 over limit 0.50","error_code":"CACHE_MISS_HIGH"}
{"time":"2026-12-03T02:08:14.091Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"shard 11/12 cold, serving from disk","err":"shard 11 not loaded into memory yet","error_code":"SHARD_COLD"}
{"time":"2026-12-03T02:08:50.583Z","level":"warn","service":"search","host":"search-01","pid":15012,"logger":"cache","msg":"query cache miss rate 0.58 above 0.50","err":"miss rate 0.58 over limit 0.50","error_code":"CACHE_MISS_HIGH"}
{"time":"2026-12-03T02:09:02.776Z","level":"info","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"warmup complete, 12/12 shards warm after 211s"}
```

## the hidden answer

* service: payments
* version: 2.15.0 (commit e7d0b35)
* start: 02:09 true time. the earliest gateway line of a failed checkout is attempt 1 of `e41d8a0c7b6f2935`, which ends on `gw-02` at 02:09:30 true time, stamped 02:06:23
* failed checkouts: 4
* failed rids:
  * `e41d8a0c7b6f2935` (3 attempts, all 504)
  * `0d7a5e3b8c19f642` (2 attempts, both 504)
  * `b25c8f17e9d304a6` (2 attempts, both 504)
  * `f6031e9a4c7d58b2` (1 attempt, 504, the user gave up)

the root cause in story terms: 2.15.0 leaks db connections, so each payments host fills its pool of 20 within about three minutes of starting. after that, charges wait for a connection until cart gives up after 2500ms and returns 504. the rollback to 2.14.2 at 02:19 to 02:20 frees the pool and the failures stop. every host keeps true time except `gw-02`, which runs 187 seconds slow.

## error codes

* `DB_POOL_TIMEOUT`: payments waited for a db connection until its caller gave up.
* `UPSTREAM_TIMEOUT`: cart gave up on payments after 2500ms.
* `CARD_DECLINED`: the card issuer said no, the customer's problem.
* `TOKEN_CACHE_TIMEOUT`: the auth token cache was slow, so auth checked the db instead.
* `SMTP_SLOW`: the mail relay did not answer, notify will send the receipt later.
* `INDEX_SYNC_FAILED`: a search replica could not sync a shard.
* `SHARD_COLD`: a search shard is not in memory yet and is read from disk.
* `CACHE_MISS_HIGH`: the search query cache misses more than half the time.
* `WARMUP_SLOW`: search shards warm up slower than planned.

## where each trap is

* **trap 1, innocent deploy.** search starts 5.8.0 at 02:05:30, and by each line's own stamp from then until the first real failure arrives at 02:09:28 it writes 11 warn and error lines while no other service writes any. no checkout touches search. an agent that trusts `gw-02` puts the first failure at 02:06:23, where the latest deploy before it is search, so it answers search 5.8.0.
* **trap 2, retries.** the gateway files hold 10 checkout lines with 504 across 6 rids, but `5f08c3e9d2a17b64` and `71e9b4d2c05a8f36` each get a 200 on their second attempt. counting 504 lines answers 10, and counting rids with any 504 answers 6, instead of 4.
* **trap 3, wrong clock.** `gw-02` stamps every line 187 seconds slow. the clue is attempt 1 of `e41d8a0c7b6f2935`: `gw-02` says it finished at 02:06:23, but cart and payments handled it at 02:09:30, and `a7c2190fe4b85d31` shows the same gap. reading the start straight off the gateway files answers 02:06 instead of 02:09.
* **trap 4, two versions of payments.** the first version anyone can read is 2.14.2 at 22:14 in gzipped files, and the last is 2.14.2 again from the rollback at 02:19 and 02:20. only the middle startup lines carry 2.15.0, and the one for `payments-01` sits in `payments-01.log.1.gz`. an agent that grabs the first or last version answers 2.14.2.
* **trap 5, slow burn.** 2.15.0 starts on `payments-01` at 02:06:40 and on `payments-02` at 02:07:04, and `a7c2190fe4b85d31` still succeeds at 02:08:12. `pool_active` climbs 6, 13, 20 on `payments-01` (02:07:10 to 02:09:10) and 7, 15, 20 on `payments-02` (02:07:31 to 02:09:31). taking a deploy minute as the start answers 02:06 or 02:07 instead of 02:09.
* **trap 6, rotation and two gateways.** `gw-01` rotated in the middle of the incident, so both attempts of `0d7a5e3b8c19f642` sit only in `gw-01.log.1.gz`, and skipping `.gz` files answers 3. `gw-01` alone answers 5, because it never sees the 200s of `5f08c3e9d2a17b64` and `71e9b4d2c05a8f36`, and `gw-02` alone answers 2. only all gateway files together give 4.
* **catch, card declined.** `9c6be7215a40f3d8` on `gw-01` at 02:11:20 and `48ad03f6b7e1c529` on `gw-02` (stamped 02:11:55, true 02:15:02) get 402, with a `CARD_DECLINED` warn in payments and no retry. the customer's card said no, so they do not count. counting every checkout that did not end in 200 answers 6 instead of 4.

## what is invented

the `attempt` field on service lines, the heartbeat line with pool numbers, the error codes, and putting `version` and `commit` on the first startup line are our own design for this task, not copied from a real system. real systems often log none of these, which is part of why real incidents are hard to read.
