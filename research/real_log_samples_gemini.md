# Real Public Log Samples

All lines below are verbatim from fetched public sources (long lines trimmed with `[trimmed]`). Nothing is invented.

---

## 1. Access Logs

**NGINX default combined format**
Source: `https://raw.githubusercontent.com/elastic/examples/master/Common%20Data%20Formats/nginx_logs/nginx_logs`
```text
93.180.71.3 - - [17/May/2015:08:05:32 +0000] "GET /downloads/product_1 HTTP/1.1" 304 0 "-" "Debian APT-HTTP/1.3 (0.8.16~exp12ubuntu10.21)"
93.180.71.3 - - [17/May/2015:08:05:23 +0000] "GET /downloads/product_1 HTTP/1.1" 304 0 "-" "Debian APT-HTTP/1.3 (0.8.16~exp12ubuntu10.21)"
37.26.93.214 - - [17/May/2015:08:05:38 +0000] "GET /downloads/product_2 HTTP/1.1" 404 319 "-" "Go 1.1 package http"
```
*(Note: consecutive lines `:32` then `:23` are out of timestamp order.)*

**NGINX JSON access log with `request_id`**
Source: `https://github.com/allinurl/goaccess/issues/2145`
```json
{"time_local":"11/Jul/2021:03:13:10 +0200","remote_addr":"192.168.0.1","remote_user":"","request_method":"OPTIONS","request_uri":"/api/example_services?filter=%7B%22where%22:%7B%22deactivated%22:false%7D%7D","server_protocol":"HTTP/2.0","status": "204","body_bytes_sent":"0","request_time":"0.023","http_referrer":"https://example.domain.org/","http_user_agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 14_4_2 like Mac OS X) [trimmed]","http_x_forwarded_for": "","request_id": "e40ae239c4e0a521352132d4fde693c1","requested_domain": "example.domain.org"}
```

**Apache combined format (bot 404)**
Source: `https://raw.githubusercontent.com/elastic/examples/master/Common%20Data%20Formats/apache_logs/apache_logs`
```text
66.249.73.185 - - [17/May/2015:10:05:22 +0000] "GET /doc/index.html?org/elasticsearch/action/search/SearchResponse.html HTTP/1.1" 404 294 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
```

**Envoy default text access log**
Source: `https://www.envoyproxy.io/docs/envoy/latest/configuration/observability/access_log/usage`
```text
[2016-04-15T20:17:00.310Z] "POST /api/v1/locations HTTP/2" 204 - 154 0 226 100 "10.0.35.28" "nsq2http" "cc21d9b0-cf5c-432b-8c7e-98aeb7988cd2" "locations" "tcp://10.0.2.1:80"
```

**HAProxy HTTP log format**
Source: `https://github.com/haproxy/haproxy/issues/2751`
```text
2024-08-26T09:29:02.547581-06:00 testserver haproxy[284569]: <134>Aug 26 09:29:02 haproxy[284569]: 192.168.69.101:45382 [26/Aug/2024:09:29:02.545] www~ front3/pdafront32 0/0/0/-1/1 502 208 - - SH-- 5/5/3/3/0 0/0 {front3.domain.com|} "POST https://front3.domain.com/front1 HTTP/2.0"
```

**OpenStack WSGI access log (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log`
```text
nova-api.log.1.2017-05-16_13:53:08 2017-05-16 00:00:00.008 25746 INFO nova.osapi_compute.wsgi.server [req-38101a0b-2096-447d-96ea-a692162415ae 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "GET /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/detail HTTP/1.1" status: 200 len: 1893 time: 0.2477829
```

---

## 2. JSON App Logs

**zerolog**
Source: `https://raw.githubusercontent.com/rs/zerolog/master/README.md`
```json
{"time":1516387573,"level":"debug","foo":"bar","message":"some debug message"}
{"level":"error","error":"seems we have an error here","time":1609085256}
{"time":1516133263,"level":"fatal","error":"A repo man spends his life getting into tense situations","service":"myservice","message":"Cannot start myservice"}
```

**logrus**
Source: `https://raw.githubusercontent.com/sirupsen/logrus/master/README.md`
```json
{"animal":"walrus","level":"info","msg":"A group of walrus emerges from the ocean","size":10,"time":"2014-03-10 19:57:38.562264131 -0400 EDT"}
{"level":"warning","msg":"The group's number increased tremendously!","number":122,"omg":true,"time":"2014-03-10 19:57:38.562471297 -0400 EDT"}
```

**pino**
Source: `https://raw.githubusercontent.com/pinojs/pino/main/README.md`
```json
{"level":30,"time":1531171074631,"msg":"hello world","pid":657,"hostname":"Davids-MBP-3.fritz.box"}
```

**Spring Boot structured JSON (ECS, Logstash, GELF)**
Source: `https://raw.githubusercontent.com/spring-projects/spring-boot/main/documentation/spring-boot-docs/src/docs/antora/modules/reference/pages/features/logging.adoc`
```json
{"@timestamp":"2024-01-01T10:15:00.067462556Z","log":{"level":"INFO","logger":"org.example.Application"},"process":{"pid":39599,"thread":{"name":"main"}},"service":{"name":"simple"},"message":"No active profile set, falling back to 1 default profile: \"default\"","ecs":{"version":"8.11"}}
{"@timestamp":"2024-01-01T10:15:00.111037681+02:00","@version":"1","message":"No active profile set, falling back to 1 default profile: \"default\"","logger_name":"org.example.Application","thread_name":"main","level":"INFO","level_value":20000}
```

---

## 3. Startup or Version Lines

**Gunicorn startup (with version and worker PIDs)**
Source: `https://github.com/benoitc/gunicorn/issues/3233`
```text
Jul 04 15:36:27 webapps wsgi.sh[3129704]: [2024-07-04 15:36:26 +0200] [3129704] [INFO] Starting gunicorn 21.2.0
Jul 04 15:36:27 webapps wsgi.sh[3129704]: [2024-07-04 15:36:26 +0200] [3129704] [INFO] Listening at: unix:aiwa.sock (3129704)
Jul 04 15:36:27 webapps wsgi.sh[3129705]: [2024-07-04 15:36:27 +0200] [3129705] [INFO] Booting worker with pid: 3129705
```

**Uvicorn startup**
Source: `https://github.com/Kludex/uvicorn/issues/941`
```text
INFO: Started server process [xxx]
INFO: Application startup complete.
INFO: Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

**Spring Boot startup**
Source: `https://github.com/spring-projects/spring-boot/issues/37084`
```text
2023-08-23T06:53:41.340Z INFO 405 --- [ main] o.s.b.w.embedded.tomcat.TomcatWebServer : Tomcat started on port 8080 (http) with context path ''
2023-08-23T06:53:41.353Z INFO 405 --- [ main] o.s.s.petclinic.PetClinicApplication : Started PetClinicApplication in 330.329 seconds (process running for 330.592)
```

**Apache Spark startup (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/Spark/Spark_2k.log`
```text
17/06/09 20:10:41 INFO util.Utils: Successfully started service 'sparkExecutorActorSystem' on port 55904.
```

---

## 4. Error and Retry Lines

**NGINX upstream timeout**
Source: `https://github.com/kubernetes/ingress-nginx/issues/3469`
```text
2018/11/27 07:26:12 [error] 725#725: *2102 upstream timed out (110: Connection timed out) while connecting to upstream, client: 192.168.3.22, server: <my domain>, request: "GET / HTTP/1.1", subrequest: "/_external-auth-Lw", upstream: "http://172.16.99.10:80/oauth2/auth", host: "<my domain>"
```

**Envoy upstream response timeout (`UT`)**
Source: `https://github.com/envoyproxy/envoy/issues/9242`
```text
[05/12/2019T16:14:53+0000 1575562493] method=POST authority=localhost:443 txId=- request=/StudentService/get alpn=HTTP/2 response_flag=UT ssl_protocol=TLSv1.3 ssl_cipher=TLS_AES_128_GCM_SHA256 status=200 status_details=upstream_response_timeout request_size=84 response_size=0 envoy_request_id=52220e61-e045-4dc7-bdc3-c8b5e77dd2ee user-agent=grpc-go/1.24.0 xFor=49.207.48.241 x-envoy-upstream-service-time=- total_time_ms=15001 upstream=127.0.0.1:7000
```

**Istio/Envoy retry/burst lines sharing one request ID (out of order)**
Source: `https://github.com/istio/istio/issues/27875`
```text
[2020-10-09T22:18:07.468Z] "POST /api/v1/assets HTTP/1.1" 0 DC "-" "-" 2874 0 46451 - "-" "Go-http-client/1.1" "ce789330-efd2-4312-8a86-abd8b1f50e14" "foo-service.bar.svc" "100.96.81.58:3000" [trimmed]
[2020-10-09T22:18:07.465Z] "POST /api/v1/assets HTTP/1.1" 0 DC "-" "-" 2874 0 46454 - "-" "Go-http-client/1.1" "ce789330-efd2-4312-8a86-abd8b1f50e14" "foo-service.bar.svc" "100.96.81.58:3000" [trimmed]
```

**Gunicorn worker timeout & exit**
Source: `https://github.com/benoitc/gunicorn/issues/3233`
```text
Jul 05 09:13:44 webapps wsgi.sh[3129704]: [2024-07-05 09:13:44 +0200] [3129704] [CRITICAL] WORKER TIMEOUT (pid:3129714)
Jul 05 09:13:44 webapps wsgi.sh[3129704]: [2024-07-05 09:13:44 +0200] [3129704] [ERROR] Worker (pid:3129714) exited with code 1
```

**ZooKeeper timeout and broken connection (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/Zookeeper/Zookeeper_2k.log`
```text
2015-07-29 17:41:44,747 - INFO  [QuorumPeer[myid=1]/0:0:0:0:0:0:0:0:2181:FastLeaderElection@774] - Notification time out: 3200
2015-07-29 19:13:24,282 - WARN  [RecvWorker:188978561024:QuorumCnxManager$RecvWorker@762] - Connection broken for id 188978561024, my id = 1, error = 
```

**Linux auth failure / logrotate error (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/Linux/Linux_2k.log`
```text
Jun 14 15:16:01 combo sshd(pam_unix)[19939]: authentication failure; logname= uid=0 euid=0 tty=NODEVssh ruser= rhost=218.188.2.4 
```

---

## 5. Health Lines

**Gunicorn Kubernetes health probe (`kube-probe`)**
Source: `https://github.com/benoitc/gunicorn/issues/1781`
```text
"GET /healthz HTTP/1.1" 200 2 "-" "kube-probe/1.8"
```

**NGINX Kubernetes liveness/readiness probes**
Source: `https://github.com/kubernetes/kubernetes/issues/90108`
```text
10.8.224.1 - - [13/Apr/2020:12:22:22 +0000] "GET /api/stats HTTP/1.1" 200 1106 "-" "kube-probe/1.13+"
192.168.5.113 - - [17/Apr/2020:20:22:49 +0000] "GET /ready HTTP/1.1" 404 154 "-" "kube-probe/1.17" "-"
2020/04/17 20:22:49 [error] 7#7: *1 open() "/usr/share/nginx/html/ready" failed (2: No such file or directory), [trimmed] request: "GET /ready HTTP/1.1", host: "100.120.246.132:80"
```

**Thunderbird NTP sync & periodic daemon sweep (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/Thunderbird/Thunderbird_2k.log`
```text
- 1131566463 2005.11.09 cn142 Nov 9 12:01:03 cn142/cn142 ntpd[7467]: synchronized to 10.100.20.250, stratum 3
- 1131566474 2005.11.09 tbird-sm1 Nov 9 12:01:14 src@tbird-sm1 ib_sm.x[24904]: [ib_sm_sweep.c:1482]: No configuration change required
```

**OpenStack periodic compute resource audit (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log`
```text
nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 00:00:14.266 2931 INFO nova.compute.resource_tracker [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Final resource view: name=cp-1.slowvm1.tcloud-pg0.utah.cloudlab.us phys_ram=64172MB used_ram=2560MB [trimmed]
```

---

## 6. Rotation Naming

**`logrotate` man page directives and naming conventions**
Source: `https://man7.org/linux/man-pages/man8/logrotate.8.html`
```text
compress — Old versions of log files are compressed with gzip(1) by default.
dateext — Archive old versions of log files adding a date extension like YYYYMMDD instead of simply adding a number.
dateformat format_string — Specify the extension for dateext using the notation similar to strftime(3) function. Only %Y %m %d %H %M %S %V and %s specifiers are allowed.
```

**`logrotate` example config**
Source: `https://raw.githubusercontent.com/logrotate/logrotate/master/examples/logrotate.conf`
```text
/var/log/httpd/access.log
{
    rotate 5
    mail www@my.org
    size 100k
    sharedscripts
    postrotate
        /usr/bin/killall -HUP httpd
    endscript
}
```

**OpenStack rotated file names embedded in logs (loghub)**
Source: `https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log`
```text
nova-api.log.1.2017-05-16_13:53:08
nova-compute.log.1.2017-05-16_13:55:31
```

**Spring Boot Logback rolling pattern**
Source: `https://raw.githubusercontent.com/spring-projects/spring-boot/main/documentation/spring-boot-docs/src/docs/antora/modules/reference/pages/features/logging.adoc`
```text
${LOG_FILE}.%d{yyyy-MM-dd}.%i.gz
```
