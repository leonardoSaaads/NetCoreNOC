# MQTT, as a plugin

NetCoreNOC does not speak MQTT. This is what a customer brings when a case is on a device that
does: a small MCP server that looks at **their** broker, and the plugin that says where it is. Copy
the folder to reach anything else NetCoreNOC does not speak.

| File | What it is |
| --- | --- |
| `plugin.yaml` | The plugin: its two fields and its address. This is what you add in NetCoreNOC. |
| `server.py` | The MCP server, on the official Python SDK: four tools, each one function. |
| `mqtt.py` | The protocol, on Python's standard library alone. |
| `Dockerfile`, `requirements.txt` | Its image: unprivileged, writes nothing. |
| `compose.yaml` | One customer's container beside the appliance, on a network of its own. |

| Tool | What it does |
| --- | --- |
| `broker_check` | Connects: whether the broker answers and accepts this user. |
| `broker_status` | Reads the broker's own counters (`$SYS`). |
| `topic_read` | Listens to a topic for some seconds. |
| `topic_publish` | Publishes one message. It changes something, so it is off until you let it. |

## 1. Run the server

**Compose.** Two files hold the secrets; only the container's user reads them.

```bash
mkdir -p secrets && sh -c 'umask 077; cat > secrets/acme_mqtt_password'
```

```bash
sh -c 'umask 077; openssl rand -hex 32 > secrets/acme_mqtt_token' && sudo chown 10001 secrets/acme_mqtt_*
```

Set `ACME_MQTT_HOST` (and `ACME_MQTT_USER`, `ACME_MQTT_PORT` if needed) in `.env`, then:

```bash
docker compose -f docker-compose.yml -f examples/plugins/mqtt/compose.yaml up -d --build
```

**Kubernetes.** Push the image to your registry, create the Secret with `MQTT_PASSWORD` and
`PLUGIN_TOKEN`, and add the server to `plugins.servers` in the chart's values: the comment there is
this example. The chart gives it a NetworkPolicy that lets only the appliance in, and out only to
the broker.

## 2. Add the plugin

1. Open the customer → **Routines** → **Add plugin** → **Import a file**, and choose `plugin.yaml`.
2. Fill in the address and the token. Because the address is inside your network, a super admin
   turns on **May reach addresses inside this network**.
3. **Save and review**: choose the tools routines and agents may use, and trust it.

A routine's step is then **Use a plugin**, and the customer's agents see the same tools.

## One customer, one container

Each customer has its own container, token and network; a second one is a copy of all three. That is
what keeps a server somebody wrote for one customer from ever reaching another's — not a promise in
its code.
