# Real log samples (public sources)

Collected 2026-12-03. Every line below was copied from a page or file fetched that day.
Long lines are trimmed with `…`. Nothing here was invented. Notes in *italics* are my
observations about the fetched data.

---

## 1. Access logs

### nginx `combined` format definition
Source: https://nginx.org/en/docs/http/ngx_http_log_module.html
```
log_format combined '$remote_addr - $remote_user [$time_local] '
                    '"$request" $status $body_bytes_sent '
                    '"$http_referer" "$http_user_agent"';
```
*The same page documents `escape=json` for `log_format` (since 1.11.8) and `access_log ... gzip`.*

### Real nginx combined lines (Elastic examples dataset, 51,462 lines)
Source: https://raw.githubusercontent.com/elastic/examples/master/Common%20Data%20Formats/nginx_logs/nginx_logs
```
93.180.71.3 - - [17/May/2015:08:05:32 +0000] "GET /downloads/product_1 HTTP/1.1" 304 0 "-" "Debian APT-HTTP/1.3 (0.8.16~exp12ubuntu10.21)"
93.180.71.3 - - [17/May/2015:08:05:23 +0000] "GET /downloads/product_1 HTTP/1.1" 304 0 "-" "Debian APT-HTTP/1.3 (0.8.16~exp12ubuntu10.21)"
80.91.33.133 - - [17/May/2015:08:05:24 +0000] "GET /downloads/product_1 HTTP/1.1" 304 0 "-" "Debian APT-HTTP/1.3 (0.8.16~exp12ubuntu10.17)"
217.168.17.5 - - [17/May/2015:08:05:02 +0000] "GET /downloads/product_2 HTTP/1.1" 404 337 "-" "Debian APT-HTTP/1.3 (0.8.10.3)"
199.16.156.125 - - [02/Jun/2015:03:06:57 +0000] "GET /downloads/product_2 HTTP/1.1" 200 1768 "-" "Twitterbot/1.0"
195.211.120.148 - - [25/May/2015:11:05:22 +0000] "GET /downloads/product_2 HTTP/1.1" 416 221 "-" "Debian APT-HTTP/1.3 (1.0.9.2ubuntu2)"
```
*Measured: about half of consecutive lines step backwards in time (25,443 of 51,461), all by
60 s or less. Status mix is very lopsided: 404 = 33,876, 304 = 13,330, 200 = 4,028, 206 = 186,
403 = 38, 416 = 4. Second-level timestamps only. Exact duplicate lines occur (the two 416 lines).*

### Envoy default access log format and example
Source: https://www.envoyproxy.io/docs/envoy/latest/configuration/observability/access_log/usage
```
[%START_TIME%] "%REQUEST_HEADER(:METHOD)% %REQUEST_HEADER(X-ENVOY-ORIGINAL-PATH?:PATH)% %PROTOCOL%"
%RESPONSE_CODE% %RESPONSE_FLAGS% %BYTES_RECEIVED% %BYTES_SENT% %DURATION%
%RESPONSE_HEADER(X-ENVOY-UPSTREAM-SERVICE-TIME)% "%REQUEST_HEADER(X-FORWARDED-FOR)%" "%REQUEST_HEADER(USER-AGENT)%"
"%REQUEST_HEADER(X-REQUEST-ID)%" "%REQUEST_HEADER(:AUTHORITY)%" "%UPSTREAM_HOST%"

[2016-04-15T20:17:00.310Z] "POST /api/v1/locations HTTP/2" 204 - 154 0 226 100 "10.0.35.28"
"nsq2http" "cc21d9b0-cf5c-432b-8c7e-98aeb7988cd2" "locations" "tcp://10.0.2.1:80"
```
*(The example is one log line, wrapped on the page.) Note `-` for empty response flags,
and both total duration (226) and upstream time (100) are logged.*

### HAProxy HTTP log format examples
Source: https://docs.haproxy.org/2.8/configuration.html (sections 8.2.3 and 8.9).
*The doc says of section 8.9: "real-world examples … Some of them have been made up by hand."*
```
haproxy[14389]: 10.0.1.2:33317 [06/Feb/2009:12:14:14.655] http-in static/srv1 10/0/30/69/109 200 2750 - - ---- 1/1/1/1/0 0/0 {1wt.eu} {} "GET /index.html HTTP/1.1"
haproxy[674]: 127.0.0.1:33318 [15/Oct/2003:08:31:57.130] px-http px-http/srv1 6559/0/7/147/6723 200 243 - - ---- 5/3/3/1/0 0/0 "HEAD / HTTP/1.0"
haproxy[674]: 127.0.0.1:33319 [15/Oct/2003:08:31:57.149] px-http px-http/srv1 6559/1230/7/147/6870 200 243 - - ---- 324/239/239/99/0 0/9 "HEAD / HTTP/1.0"
haproxy[674]: 127.0.0.1:33320 [15/Oct/2003:08:32:17.925] px-http px-http/srv1 9/0/7/14/30 502 243 - - PH-- 3/2/2/0/0 0/0 "GET /cgi-bin/bug.cgi? HTTP/1.0"
```
*Timer field `Tq/Tw/Tc/Tr/Tt` splits latency into phases; `PH--` termination flags explain a 502.*

### OpenStack nova API access lines (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log
(first column in loghub is the source file name, dropped here)
```
2017-05-16 00:00:00.008 25746 INFO nova.osapi_compute.wsgi.server [req-38101a0b-2096-447d-96ea-a692162415ae 113d3a99… 54fadb41… - - -] 10.11.10.1 "GET /v2/54fadb41…/servers/detail HTTP/1.1" status: 200 len: 1893 time: 0.2477829
2017-05-16 00:00:00.272 25746 INFO nova.osapi_compute.wsgi.server [req-9bc36dd9-91c5-4314-898a-47625eb93b09 113d3a99… 54fadb41… - - -] 10.11.10.1 "GET /v2/54fadb41…/servers/detail HTTP/1.1" status: 200 len: 1893 time: 0.2577181
2017-05-16 00:00:17.531 25793 INFO nova.metadata.wsgi.server [-] 10.11.21.122,10.11.10.1 "GET /openstack/2013-10-17/user_data HTTP/1.1" status: 404 len: 176 time: 0.0010660
```
*Measured over 1,017 nova-api request lines: latency p10 0.088 s, p50 0.259, p90 0.286,
p99 0.500, max 0.712 (tight body, long tail). Gap between lines p10 0.014 s, p50 0.275 s,
p90 1.28 s, max 9.8 s (bursty). Lines without a request carry `[-]` instead of a req id.*

---

## 2. JSON / structured app logs

### Spring Boot structured logging (ECS and GELF)
Source: https://docs.spring.io/spring-boot/reference/features/logging.html
```
{"@timestamp":"2024-01-01T10:15:00.067462556Z","log":{"level":"INFO","logger":"org.example.Application"},"process":{"pid":39599,"thread":{"name":"main"}},"service":{"name":"simple"},"message":"No active profile set, falling back to 1 default profile: \"default\"","ecs":{"version":"8.11"}}
{"version":"1.1","short_message":"No active profile set, falling back to 1 default profile: \"default\"","timestamp":1725958035.857,"level":6,"_level_name":"INFO","_process_pid":47649,"_process_thread_name":"main","_log_logger":"org.example.Application"}
```

### zerolog (Go)
Source: https://raw.githubusercontent.com/rs/zerolog/master/README.md
```
{"time":1516134303,"level":"info","message":"hello world"}
{"level":"debug","Scale":"833 cents","Interval":833.09,"time":1562212768,"message":"Fibonacci is everywhere"}
{"time":1516387573,"level":"debug","foo":"bar","message":"some debug message"}
```

### pino (Node)
Source: https://raw.githubusercontent.com/pinojs/pino/main/README.md
```
{"level":30,"time":1531171074631,"msg":"hello world","pid":657,"hostname":"Davids-MBP-3.fritz.box"}
{"level":30,"time":1531171082399,"msg":"hello child!","pid":657,"hostname":"Davids-MBP-3.fritz.box","a":"property"}
```

### logrus (Go), JSON and text
Source: https://raw.githubusercontent.com/sirupsen/logrus/master/README.md
```
{"animal":"walrus","level":"info","msg":"A group of walrus emerges from the ocean","size":10,"time":"2014-03-10 19:57:38.562264131 -0400 EDT"}
time="2015-03-26T01:27:38-04:00" level=warning msg="The group's number increased tremendously!" number=122 omg=true
```

### Online Boutique (GoogleCloudPlatform/microservices-demo): field names from source code
These are NOT log output; the repo does not ship sample logs. Field names come from the code.
- https://raw.githubusercontent.com/GoogleCloudPlatform/microservices-demo/main/src/frontend/main.go
  logrus JSONFormatter with FieldMap: time → `timestamp`, level → `severity`, msg → `message`.
- https://raw.githubusercontent.com/GoogleCloudPlatform/microservices-demo/main/src/frontend/middleware.go
  per-request fields: `http.req.path`, `http.req.method`, `http.req.id`, `session`,
  then on completion `http.resp.took_ms`, `http.resp.status`, `http.resp.bytes`;
  messages `"request started"` and `"request complete"`.
- https://raw.githubusercontent.com/GoogleCloudPlatform/microservices-demo/main/src/paymentservice/logger.js
  pino with `name: 'paymentservice-server'`, `messageKey: 'message'`, level emitted as `severity`.
- checkoutservice main.go messages: `"starting to listen on tcp: %q"`, `"warn: Failed to create trace exporter: %v"`.

### OpenTelemetry log data model, top-level fields
Source: https://raw.githubusercontent.com/open-telemetry/opentelemetry-specification/main/specification/logs/data-model.md
```
| Timestamp | Time when the event occurred. |
| ObservedTimestamp | Time when the event was observed. |
| TraceId | Request trace ID. |
| SpanId | Request span ID. |
| SeverityText | The severity text (also known as log level). |
| SeverityNumber | Numerical value of the severity. |
| Body | The body of the log record. |
| Resource | Describes the observed entity that generated the log. |
| Attributes | Additional information about the event. |
```

### Elastic Common Schema `log.*` fields
Source: https://www.elastic.co/guide/en/ecs/current/ecs-log.html
```
log.level  Original log level of the log event. …
log.logger The name of the logger inside an application. … example: org.elasticsearch.boo…
```

---

## 3. Startup, version and deploy lines

### Spring Boot startup
Source: https://docs.spring.io/spring-boot/reference/features/logging.html
```
2026-11-17T03:48:15.430Z  INFO 12526 --- [myapp] [           main] o.s.b.d.f.logexample.MyApplication       : Starting MyApplication using Java 25.0.5.0.3 with PID 12526 (/opt/apps/myapp.jar started by myuser in /opt/apps/)
2026-11-17T03:48:15.441Z  INFO 12526 --- [myapp] [           main] o.s.b.d.f.logexample.MyApplication       : No active profile set, falling back to 1 default profile: "default"
2026-11-17T03:48:17.827Z  INFO 12526 --- [myapp] [           main] o.s.boot.tomcat.TomcatWebServer          : Tomcat initialized with port 8080 (http)
2026-11-17T03:48:18.777Z  INFO 12526 --- [myapp] [           main] o.s.b.d.f.logexample.MyApplication       : Started MyApplication in 4.531 seconds (process running for 5.324)
```
*Startup is several lines over ~3 s, not one line. The app version itself is not printed by
default; runtime version and PID are.*

### Hadoop MapReduce app master start (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Hadoop/Hadoop_2k.log
```
2015-10-18 18:01:47,978 INFO [main] org.apache.hadoop.mapreduce.v2.app.MRAppMaster: Created MRAppMaster for application appattempt_1445144423722_0020_000001
2015-10-18 18:01:48,963 INFO [main] org.apache.hadoop.mapreduce.v2.app.MRAppMaster: Executing with tokens:
2015-10-18 18:01:49,228 INFO [main] org.apache.hadoop.mapreduce.v2.app.MRAppMaster: Using mapred newApiCommitter.
```

### Spark executor start (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Spark/Spark_2k.log
```
17/06/09 20:10:40 INFO executor.CoarseGrainedExecutorBackend: Registered signal handlers for [TERM, HUP, INT]
17/06/09 20:10:40 INFO spark.SecurityManager: Changing view acls to: yarn,curi
```

### Kubernetes rollout (kubectl output and deployment events)
Source: https://raw.githubusercontent.com/kubernetes/website/main/content/en/docs/concepts/workloads/controllers/deployment.md
```
Waiting for rollout to finish: 2 out of 3 new replicas have been updated...
deployment "nginx-deployment" successfully rolled out
Normal  ScalingReplicaSet  24s   deployment-controller  Scaled up replica set nginx-deployment-1564180365 to 1
Normal  ScalingReplicaSet  22s   deployment-controller  Scaled down replica set nginx-deployment-2035384211 to 2
Normal  ScalingReplicaSet  19s   deployment-controller  Scaled up replica set nginx-deployment-1564180365 to 3
```
*Rolling deploy: old and new versions serve side by side for a while.*

### Online Boutique startup (from source code, not output)
Source: https://raw.githubusercontent.com/GoogleCloudPlatform/microservices-demo/main/src/frontend/main.go
```
log.Info("Tracing enabled.")
log.Infof("starting server on %s:%s", addr, srvPort)
```

*Could not get real uvicorn or gunicorn startup lines: their README and docs pages
(encode/uvicorn docs/index.md, README.md, docs/deployment/index.md; benoitc/gunicorn README.md,
docs/content/run.md) fetched fine but contain no sample output lines.*

---

## 4. Error, retry and timeout lines

### Hadoop IPC retry and lease renewal (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Hadoop/Hadoop_2k.log
```
2015-10-18 18:05:27,570 WARN [LeaseRenewer:msrabi@msra-sa-41:9000] org.apache.hadoop.hdfs.LeaseRenewer: Failed to renew lease for [DFSClient_NONMAPREDUCE_1537864556_1] for 30 seconds.  Will retry shortly ...
2015-10-18 18:05:28,570 WARN [LeaseRenewer:msrabi@msra-sa-41:9000] org.apache.hadoop.hdfs.LeaseRenewer: Failed to renew lease for [DFSClient_NONMAPREDUCE_1537864556_1] for 31 seconds.  Will retry shortly ...
2015-10-18 18:06:03,856 INFO [RMCommunicator Allocator] org.apache.hadoop.ipc.Client: Retrying connect to server: msra-sa-41:8030. Already tried 0 time(s); retry policy is RetryUpToMaximumCountWithFixedSleep(maxRetries=10, sleepTime=1000 MILLISECONDS)
2015-10-18 18:06:05,888 INFO [RMCommunicator Allocator] org.apache.hadoop.ipc.Client: Retrying connect to server: msra-sa-41:8030. Already tried 0 time(s); retry policy is RetryUpToMaximumCountWithFixedSleep(maxRetries=10, sleepTime=1000 MILLISECONDS)
2015-10-18 18:04:11,034 ERROR [RMCommunicator Allocator] org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator: Container complete event for unknown container id container_1445144423722_0020_01_000012
2015-10-18 18:06:26,029 FATAL [IPC Server handler 13 on 62270] org.apache.hadoop.mapred.TaskAttemptListenerImpl: Task: attempt_1445144423722_0020_m_000002_0 - exited : java.net.NoRouteToHostException: …
```
*Retry loops really are clockwork (exactly 1.000 s apart, same millisecond). Retries are logged
at INFO, not WARN. The real failure is one level up (FATAL) and far rarer than the retry noise.
The 2k loghub samples contain zero continuation lines (every line starts with a timestamp).*

### OpenStack recurring warning (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log
```
2017-05-16 00:00:20.345 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868…
2017-05-16 00:01:01.698 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868…
```
*Harmless WARNING repeated with the same request id from a background task.*

### ZooKeeper (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Zookeeper/Zookeeper_2k.log
```
2015-07-29 17:41:44,747 - INFO  [QuorumPeer[myid=1]/0:0:0:0:0:0:0:0:2181:FastLeaderElection@774] - Notification time out: 3200
2015-07-29 19:04:29,071 - WARN  [SendWorker:188978561024:QuorumCnxManager$SendWorker@688] - Send worker leaving thread
2015-07-29 19:04:29,079 - WARN  [SendWorker:188978561024:QuorumCnxManager$SendWorker@679] - Interrupted while waiting for message on queue
```

### Apache httpd error log (loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Apache/Apache_2k.log
```
[Sun Dec 04 04:47:44 2005] [notice] workerEnv.init() ok /etc/httpd/conf/workers2.properties
[Sun Dec 04 04:47:44 2005] [error] mod_jk child workerEnv in error state 6
[Sun Dec 04 04:51:08 2005] [notice] jk2_init() Found child 6725 in scoreboard slot 10
```

### Linux auth failures (background noise, loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Linux/Linux_2k.log
```
Jun 14 15:16:01 combo sshd(pam_unix)[19939]: authentication failure; logname= uid=0 euid=0 tty=NODEVssh ruser= rhost=218.188.2.4
Jun 14 15:16:02 combo sshd(pam_unix)[19937]: check pass; user unknown
```

---

## 5. Health and heartbeat lines

### Kubernetes probe events
Source: https://raw.githubusercontent.com/kubernetes/website/main/content/en/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes.md
```
Normal   Pulled     53s                kubelet, node01    Successfully pulled image "registry.k8s.io/busybox:1.27.2"
Normal   Started    53s                kubelet, node01    Started container liveness
Warning  Unhealthy  10s (x3 over 20s)  kubelet, node01    Liveness probe failed: cat: can't open '/tmp/healthy': No such file or directory
Normal   Killing    10s                kubelet, node01    Container liveness failed liveness probe, will be restarted
```
*Repeated events are collapsed (`x3 over 20s`). Image tag carries the version.*

### ZooKeeper session housekeeping (periodic, loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/Zookeeper/Zookeeper_2k.log
```
2015-07-29 19:52:04,792 - INFO  [NIOServerCxn.Factory:0.0.0.0/0.0.0.0:2181:NIOServerCnxn@1001] - Closed socket connection for client /10.10.34.18:42772 which had sessionid 0x14ed93111f20005
2015-07-29 19:54:13,615 - INFO  [NIOServerCxn.Factory:0.0.0.0/0.0.0.0:2181:ZooKeeperServer@832] - Client attempting to renew session 0x24ed93119420016 at /10.10.34.13:37115
```

### HDFS block reports (high-volume routine lines, loghub)
Source: https://raw.githubusercontent.com/logpai/loghub/master/HDFS/HDFS_2k.log
```
081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_38865049064139660 terminating
081109 204005 35 INFO dfs.FSNamesystem: BLOCK* NameSystem.addStoredBlock: blockMap updated: 10.251.73.220:50010 is added to blk_7128370237687728475 size 67108864
```
*Envoy health checking page (https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/health_checking)
says health-check ejection/addition events can be logged as JSON via `event_log_path` /
event_logger, but shows no sample line.*

---

## 6. Rotation naming

### logrotate man page
Source: https://raw.githubusercontent.com/logrotate/logrotate/main/logrotate.8.in
```
delaycompress
Postpone compression of the previous log file to the next rotation cycle.
This only has effect when used in combination with compress.

…you have a logfile named mylog.foo
and want to rotate it to mylog.1.foo.gz instead of mylog.foo.1.gz.

dateext
Archive old versions of log files adding a date extension like YYYYMMDD
instead of simply adding a number.

The default value is -%Y%m%d except hourly, which uses -%Y%m%d%H as default value.
```
*Real names, therefore: `app.log`, `app.log.1` (uncompressed with delaycompress), `app.log.2.gz`, …
or with dateext + hourly: `app.log-2017051600.gz`.*

### Rotated names seen in a real dataset (loghub OpenStack file-name column)
Source: https://raw.githubusercontent.com/logpai/loghub/master/OpenStack/OpenStack_2k.log
```
nova-api.log.1.2017-05-16_13:53:08
nova-compute.log.1.2017-05-16_13:55:31
nova-scheduler.log.1.2017-05-16_13:53:08
```
*Line counts in the 2k sample: nova-api 1,060, nova-compute 933, nova-scheduler 7 — volume per
component is very uneven.*

---

## Sources tried but not used
- RCAEval README (https://raw.githubusercontent.com/phamquiluan/RCAEval/main/README.md) fetched;
  logs are in multi-GB `logs.csv` archives on external hosting, not fetched (too large for this task).
- OpenTelemetry demo, Sock Shop, Train Ticket, OpenRCA, AIOpsLab: not attempted (time box).
- uvicorn / gunicorn: pages fetched, no sample output lines in them.
