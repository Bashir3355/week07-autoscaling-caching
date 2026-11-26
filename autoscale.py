"""Run on the Docker host from the project directory."""
import math
import statistics
import subprocess
import time

MIN_REPLICAS = 2
MAX_REPLICAS = 6
HIGH_CPU = 50
LOW_CPU = 15
COOLDOWN_SECONDS = 25
SAMPLE_SECONDS = 3


def run(*arguments):
    return subprocess.check_output(arguments, text=True, timeout=35).splitlines()


def sample_cpu():
    ids = run("docker", "compose", "ps", "-q", "--status", "running", "app")
    if not ids:
        raise ValueError("No running app containers. Start Compose first.")
    readings = run("docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}", *ids)
    values = [float(reading.rstrip("%")) for reading in readings]
    if len(values) != len(ids) or any(not math.isfinite(value) for value in values):
        raise ValueError("Incomplete CPU sample.")
    return len(ids), statistics.mean(values)


def scale_target(replicas, cpu, idle_seconds):
    if cpu >= HIGH_CPU and replicas < MAX_REPLICAS:
        return replicas + 1
    if cpu <= LOW_CPU and idle_seconds >= COOLDOWN_SECONDS and replicas > MIN_REPLICAS:
        return MIN_REPLICAS
    return replicas


def main():
    low_since = None
    while True:
        try:
            replicas, cpu = sample_cpu()
            now = time.monotonic()
            if cpu > LOW_CPU:
                low_since = None
            elif low_since is None:
                low_since = now

            idle_seconds = 0 if low_since is None else now - low_since
            target = scale_target(replicas, cpu, idle_seconds)
            print(
                f"{time.strftime('%H:%M:%S')} replicas={replicas} "
                f"avg_cpu={cpu:.1f}% idle={idle_seconds:.0f}s/{COOLDOWN_SECONDS}s "
                f"target={target}",
                flush=True,
            )
            if target != replicas:
                run("docker", "compose", "up", "-d", "--no-deps", "--no-recreate",
                    "--scale", f"app={target}", "app")
                print(f"Scaled app from {replicas} to {target} replicas.", flush=True)
                low_since = None
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            print(f"Sampling or scaling error: {error}", flush=True)
            low_since = None
        time.sleep(SAMPLE_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
