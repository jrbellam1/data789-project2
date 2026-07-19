# Blue-Green Deployment Design


## 1. Strategy

I run two copies of the same API at the same time. One is called blue, the
other is called green. Blue runs on port 8001 and green runs on port 8002.
Both are built from the same Dockerfile and both talk to the same Redis.

In front of both of them sits nginx on port 8080. Clients only ever talk to
nginx. They never hit blue or green directly. Nginx is set up to forward
traffic to just one of the two at a time, whichever one is marked active.
The other one just sits there idle, ready to go if I need it.

To release a new version, I put the new code on whichever copy is currently
idle, check that it's healthy, then flip traffic over to it. Whichever
version was live before now becomes the idle one, ready for the next release.

## 2. Cutover

The `switch_traffic.sh` script handles the whole flip for me:

1. It checks the nginx config to see which one is currently active, blue or
   green, then figures out the other one is the target.
2. Before touching anything, it pings the target's health endpoint directly
   (not through nginx) up to 20 times, waiting 2 seconds between tries. If
   the target never comes up healthy, the script just stops and nothing
   changes.
3. It edits the nginx config file with a quick find and replace. It comments
   out the old active line and uncomments the target's line, so only one
   version is live at a time.
4. It tells nginx to reload with `nginx -s reload`.

The reload doesn't cause any downtime because nginx starts up new worker
processes with the updated config while the old workers just finish handling
whatever requests they're already in the middle of. It never cuts off a
request that's already in progress. It just stops sending new requests to
the old version. So if you're hitting `http://localhost:8080` the whole time,
you won't see any failed requests during the switch. You'll just notice that
at some point the responses start coming from the other version.

## 3. Health gate & rollback

Before the script changes anything, it checks the target version's health
endpoint directly, skipping nginx entirely, in a loop with retries. If the
target never reports healthy, the script bails out with an error and leaves
the nginx config alone, so traffic keeps going to whatever was already
working.

Rolling back is just running the script again. It always flips to whichever
version isn't currently active, so running it a second time undoes the first
switch and puts things back the way they were.

## 4. How this maps to Kubernetes

In Kubernetes, blue and green would each be their own Deployment instead of
a fixed container. Instead of editing a config file and reloading nginx, you
would update a Service so its label selector points at one Deployment or the
other, and Kubernetes handles the routing switch almost instantly, still
without dropping in flight connections. The health check step maps onto
Kubernetes readiness probes. A Service only sends traffic to pods that are
already passing their readiness check, so a broken new version just never
gets traffic, same idea as the health check in `switch_traffic.sh`.

## 5. Evidence

See the recorded demo.

