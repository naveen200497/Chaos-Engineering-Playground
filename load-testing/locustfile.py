"""Locust load generator simulating realistic CloudShop storefront traffic."""

import random

from locust import HttpUser, between, task

PRODUCT_IDS = ["prod-1", "prod-2", "prod-3", "prod-4"]


class CloudShopUser(HttpUser):
    wait_time = between(0.4, 1.5)

    @task(3)
    def browse_products(self):
        with self.client.get("/api/products", catch_response=True) as res:
            if res.status_code != 200:
                res.failure(f"products failed: {res.status_code}")

    @task(5)
    def list_orders(self):
        with self.client.get("/api/orders", catch_response=True) as res:
            if res.status_code != 200:
                res.failure(f"orders read failed: {res.status_code}")

    @task(2)
    def create_order(self):
        payload = {
            "product_id": random.choice(PRODUCT_IDS),
            "quantity": random.randint(1, 3),
            "customer": f"loadtest-{random.randint(1, 200)}@cloudshop.dev",
        }
        with self.client.post("/api/orders", json=payload, catch_response=True) as res:
            if res.status_code not in (200, 201):
                res.failure(f"order create failed: {res.status_code}")

    @task(1)
    def health_check(self):
        self.client.get("/healthz")
