"""Generate realistic traffic against the Task Management API.

The script uses only the Python standard library, so it runs on Windows, Linux
and macOS without installing anything:

    python scripts/generate_traffic.py                      # 3 minutes, 5 req/s
    python scripts/generate_traffic.py --duration 60 --rate 10 --overload-for 0

Traffic has two phases:

* normal:   successful CRUD requests (200, 201, 204) mixed with client errors:
            404 (task does not exist) and 422 (invalid request body).
* overload: the script first creates tasks until the MAX_TASKS limit is reached,
            so new tasks are rejected with 503 (controlled server errors).
            When the phase ends, these extra tasks are deleted again.

All tasks created by the script are deleted when it finishes (also after
Ctrl+C), so repeated runs start from the same state.
"""

from __future__ import annotations

import argparse
import collections
import http
import json
import random
import sys
import time
import urllib.error
import urllib.request

REQUEST_TIMEOUT_SECONDS = 5
# 127.0.0.1 instead of "localhost": on Windows "localhost" is tried as IPv6 (::1)
# first; the ports are published on IPv4 127.0.0.1 only, so every request would
# wait about 2 seconds for the IPv6 attempt to fail.
DEFAULT_BASE_URL = "http://127.0.0.1:8000"
PROGRESS_INTERVAL_SECONDS = 10
# Larger than any id the API will hand out during a run, so it always gives 404.
MISSING_TASK_ID = 999_999_999
# The script never keeps more than this many tasks during normal traffic.
MAX_POOL_SIZE = 10

# Relative weights of the actions in each phase.
NORMAL_MIX = {"list": 30, "create": 20, "update": 20, "delete": 10, "not_found": 10, "invalid": 10}
# No deletes during overload: a delete would free a slot and end the overload.
OVERLOAD_MIX = {"list": 30, "create": 30, "update": 20, "not_found": 10, "invalid": 10}

# Request bodies that the API must reject with 422.
INVALID_BODIES = [
    {"title": ""},                                  # empty title
    {"title": "x" * 201},                           # title too long
    {"description": "missing title"},               # required field missing
    {"title": "Valid title", "priority": "high"},   # unknown field
    {"title": "Valid title", "completed": "maybe"},  # wrong type
]


class ApiClient:
    """Sends JSON requests and returns (status code, parsed body)."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: object = None) -> tuple[int | None, object]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return response.status, _parse_json(response.read())
        except urllib.error.HTTPError as error:  # 4xx and 5xx responses
            return error.code, _parse_json(error.read())
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            return None, None  # no response at all


def _parse_json(raw: bytes) -> object:
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


class TrafficGenerator:
    """Chooses actions, sends them and counts the results."""

    def __init__(self, client: ApiClient, rng: random.Random, max_tasks: int, free_slots: int) -> None:
        self.client = client
        self.rng = rng
        self.max_tasks = max_tasks
        self.pool_limit = max(1, min(MAX_POOL_SIZE, free_slots // 2))
        self.pool: list[int] = []    # tasks created during normal traffic
        self.filler: list[int] = []  # tasks created to reach the limit for overload
        self.counter = 0
        self.by_status: collections.Counter = collections.Counter()
        self.by_action: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        self.unexpected = 0

    # -- sending and counting -------------------------------------------------

    def send(self, action: str, method: str, path: str, body: object, expected: set[int]) -> tuple[int | None, object]:
        status, data = self.client.request(method, path, body)
        self.by_status[status] += 1
        self.by_action[action][status] += 1
        if status not in expected:
            self.unexpected += 1
        return status, data

    def new_title(self) -> str:
        self.counter += 1
        return f"Generated task {self.counter}"

    # -- one step of traffic --------------------------------------------------

    def step(self, overloaded: bool) -> None:
        mix = OVERLOAD_MIX if overloaded else NORMAL_MIX
        action = self.rng.choices(list(mix), weights=list(mix.values()))[0]
        if action in ("update", "delete") and not self.pool:
            action = "list" if overloaded else "create"
        if action == "create" and not overloaded and len(self.pool) >= self.pool_limit:
            action = "delete"
        getattr(self, f"_{action}")(overloaded)

    def _list(self, overloaded: bool) -> None:
        self.send("list", "GET", "/tasks", None, {200})

    def _create(self, overloaded: bool) -> None:
        body = {"title": self.new_title(), "description": "Created by generate_traffic.py"}
        status, data = self.send("create", "POST", "/tasks", body, {503} if overloaded else {201})
        if status == 201 and isinstance(data, dict):
            self.pool.append(data["id"])

    def _update(self, overloaded: bool) -> None:
        task_id = self.rng.choice(self.pool)
        body = {"title": self.new_title(), "completed": self.rng.random() < 0.5}
        self.send("update", "PUT", f"/tasks/{task_id}", body, {200})

    def _delete(self, overloaded: bool) -> None:
        task_id = self.pool.pop(self.rng.randrange(len(self.pool)))
        self.send("delete", "DELETE", f"/tasks/{task_id}", None, {204})

    def _not_found(self, overloaded: bool) -> None:
        if self.rng.random() < 0.5:
            self.send("not_found", "PUT", f"/tasks/{MISSING_TASK_ID}", {"title": "Nobody"}, {404})
        else:
            self.send("not_found", "DELETE", f"/tasks/{MISSING_TASK_ID}", None, {404})

    def _invalid(self, overloaded: bool) -> None:
        self.send("invalid", "POST", "/tasks", self.rng.choice(INVALID_BODIES), {422})

    # -- overload phase and cleanup -------------------------------------------

    def fill_to_limit(self) -> None:
        """Create tasks until the API answers 503 (the store is full)."""
        for _ in range(self.max_tasks + 1):
            body = {"title": self.new_title(), "description": "Fills the store to MAX_TASKS"}
            status, data = self.send("fill", "POST", "/tasks", body, {201, 503})
            if status == 201 and isinstance(data, dict):
                self.filler.append(data["id"])
            else:
                return

    def release_filler(self) -> None:
        while self.filler:
            self.send("cleanup", "DELETE", f"/tasks/{self.filler.pop()}", None, {204})

    def release_pool(self) -> None:
        while self.pool:
            self.send("cleanup", "DELETE", f"/tasks/{self.pool.pop()}", None, {204})


# -- command line -------------------------------------------------------------

def positive_float(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def non_negative_float(text: str) -> float:
    value = float(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate traffic against the Task Management API.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="API address (default: %(default)s)")
    parser.add_argument("--duration", type=positive_float, default=180, help="total run time in seconds (default: %(default)s)")
    parser.add_argument("--rate", type=positive_float, default=5, help="requests per second (default: %(default)s)")
    parser.add_argument("--overload-at", type=non_negative_float, default=60,
                        help="seconds after start when the overload phase begins (default: %(default)s)")
    parser.add_argument("--overload-for", type=non_negative_float, default=60,
                        help="length of the overload phase in seconds; 0 disables it (default: %(default)s)")
    parser.add_argument("--seed", type=int, default=None, help="random seed for a repeatable request sequence")
    return parser.parse_args(argv)


def print_summary(generator: TrafficGenerator, elapsed: float) -> None:
    total = sum(generator.by_status.values())
    print()
    print(f"Summary: {total} requests in {elapsed:.1f} s ({total / elapsed:.1f} req/s)")
    print("  By status code:")
    for status in sorted(generator.by_status, key=lambda s: (s is None, s or 0)):
        name = http.HTTPStatus(status).phrase if status else "no response"
        print(f"    {status if status else '---'}  {name:<24} {generator.by_status[status]:>6}")
    print("  By action:")
    for action, statuses in sorted(generator.by_action.items()):
        detail = ", ".join(f"{s if s else 'none'}x{n}" for s, n in sorted(statuses.items(), key=lambda i: i[0] or 0))
        print(f"    {action:<10} {detail}")
    print(f"  Unexpected responses: {generator.unexpected}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # Show progress lines immediately, also when the output is redirected to a file.
    sys.stdout.reconfigure(line_buffering=True)
    client = ApiClient(args.base_url)

    status, health = client.request("GET", "/health")
    if status != 200 or not isinstance(health, dict):
        print(f"API is not reachable at {args.base_url}/health (status: {status}). Is it running?", file=sys.stderr)
        return 1
    max_tasks, stored = health["max_tasks"], health["tasks_stored"]
    if stored >= max_tasks:
        print(f"The task store is already full ({stored}/{max_tasks}); new tasks would be rejected.", file=sys.stderr)
        return 1

    generator = TrafficGenerator(client, random.Random(args.seed), max_tasks, max_tasks - stored)
    overload_enabled = args.overload_for > 0 and args.overload_at < args.duration
    print(f"Sending traffic to {args.base_url} for {args.duration:g} s at {args.rate:g} req/s "
          f"(MAX_TASKS={max_tasks}, tasks already stored={stored}).")
    if overload_enabled:
        print(f"Overload phase: from {args.overload_at:g} s to "
              f"{min(args.overload_at + args.overload_for, args.duration):g} s. Press Ctrl+C to stop early.")

    start = time.monotonic()
    interval = 1 / args.rate
    next_send = start
    next_progress = start + PROGRESS_INTERVAL_SECONDS
    overloaded = False
    try:
        while (now := time.monotonic()) < start + args.duration:
            elapsed = now - start
            should_overload = overload_enabled and args.overload_at <= elapsed < args.overload_at + args.overload_for
            if should_overload and not overloaded:
                print(f"[{elapsed:5.0f} s] Overload phase starts: filling the store up to MAX_TASKS={max_tasks}")
                generator.fill_to_limit()
                overloaded = True
            elif overloaded and not should_overload:
                print(f"[{elapsed:5.0f} s] Overload phase ends: deleting {len(generator.filler)} filler tasks")
                generator.release_filler()
                overloaded = False

            generator.step(overloaded)

            now = time.monotonic()
            if now >= next_progress:
                total = sum(generator.by_status.values())
                phase = "overload" if overloaded else "normal"
                print(f"[{now - start:5.0f} s] {phase:<8} requests sent: {total}")
                next_progress += PROGRESS_INTERVAL_SECONDS
            # Wait for the next send time; after a burst (fill or cleanup) the
            # schedule restarts from now instead of trying to catch up.
            next_send = max(next_send + interval, now)
            time.sleep(max(0.0, next_send - now))
    except KeyboardInterrupt:
        print("\nInterrupted, cleaning up the tasks created by this script ...")
    finally:
        generator.release_filler()
        generator.release_pool()
        print_summary(generator, time.monotonic() - start)

    no_response = generator.by_status[None]
    return 1 if generator.unexpected or no_response else 0


if __name__ == "__main__":
    sys.exit(main())
