# Java token-bucket rate limiter

Implements [DevPulse issue #1](https://github.com/pranavsngh36/devpulse/issues/1) as a zero-dependency, thread-safe Java example.

## Run the deterministic tests

Requires a JDK (Java 11+). From the repository root:

```bash
mkdir -p /tmp/devpulse-rate-limiter-classes
javac -d /tmp/devpulse-rate-limiter-classes \
  labs/rate-limiter/src/TokenBucketRateLimiter.java \
  labs/rate-limiter/test/TokenBucketRateLimiterTest.java
java -cp /tmp/devpulse-rate-limiter-classes TokenBucketRateLimiterTest
```

The tests use an injected `LongSupplier` clock and therefore do not sleep or depend on wall time. They cover exhaustion, fractional/deterministic refill, saturation, clock rollback, atomic multi-permit requests, invalid inputs and concurrent access.

## API

```java
TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(10, 2.0);
if (limiter.tryAcquire()) {
    // process request
}
```

The constructor takes a positive bucket `capacity`, a positive finite refill rate in tokens per second, and optionally a `LongSupplier` returning **monotonic nanoseconds** (`System::nanoTime` by default). Buckets start full. `tryAcquire()` and `tryAcquire(permits)` are non-blocking and never consume partial permits. `availableTokens()` reports the number of whole tokens without consuming them. This is not a persistent or distributed limiter.

## Design and trade-offs

- **Time and space:** Each operation is **O(1)** time and **O(1)** space. Refills are lazy; no timer/background thread is required.
- **Fractional refill:** A `double` holds fractional tokens, allowing small elapsed-time increments to accumulate. This is simple and fast, but floating-point rounding makes it unsuitable for applications requiring exact fixed-point billing semantics.
- **Concurrency:** Every public bucket operation is `synchronized` so refill and acquisition are atomic per bucket. This is correct for concurrent callers in a single JVM, with the trade-off of a per-bucket lock under contention. The supplied clock should be thread-safe and monotonic; clock rollbacks do not add tokens.
- **Burst policy:** Initial capacity is available immediately. Accumulation is capped at capacity, permitting bursts of at most `capacity` after idle periods. A request larger than capacity is rejected as invalid.
- **Scope:** A separate bucket is required for each rate-limited identity; no coordination occurs across processes or instances.
