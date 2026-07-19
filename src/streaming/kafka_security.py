"""SASL_SSL kwargs for pointing kafka-python at an Azure Event Hubs Kafka endpoint.

Local Kafka needs no auth. When EVENTHUB_CONNECTION_STRING is set (Azure bonus track),
merge these kwargs into KafkaProducer/KafkaConsumer to authenticate instead.
"""
import os


def kafka_security_kwargs() -> dict:
    conn_str = os.getenv("EVENTHUB_CONNECTION_STRING")
    if not conn_str:
        return {}
    return {
        "security_protocol": "SASL_SSL",
        "sasl_mechanism": "PLAIN",
        "sasl_plain_username": "$ConnectionString",
        "sasl_plain_password": conn_str,
    }
