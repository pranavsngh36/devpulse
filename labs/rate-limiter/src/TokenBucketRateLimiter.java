import java.util.Objects;
import java.util.function.LongSupplier;

/**
 * A thread-safe token-bucket limiter with an injectable monotonic nanosecond clock.
 * One instance models one bucket; use distinct instances for independent clients.
 */
public final class TokenBucketRateLimiter {
    private static final double NANOS_PER_SECOND = 1_000_000_000.0;

    private final int capacity;
    private final double tokensPerSecond;
    private final LongSupplier nanoTime;
    private double availableTokens;
    private long lastRefillNanos;

    public TokenBucketRateLimiter(int capacity, double tokensPerSecond) {
        this(capacity, tokensPerSecond, System::nanoTime);
    }

    public TokenBucketRateLimiter(int capacity, double tokensPerSecond, LongSupplier nanoTime) {
        if (capacity < 1) {
            throw new IllegalArgumentException("capacity must be positive");
        }
        if (!Double.isFinite(tokensPerSecond) || tokensPerSecond <= 0.0) {
            throw new IllegalArgumentException("tokensPerSecond must be positive and finite");
        }
        this.capacity = capacity;
        this.tokensPerSecond = tokensPerSecond;
        this.nanoTime = Objects.requireNonNull(nanoTime, "nanoTime");
        this.availableTokens = capacity;
        this.lastRefillNanos = nanoTime.getAsLong();
    }

    /** Attempts to consume one token without blocking. */
    public synchronized boolean tryAcquire() {
        return tryAcquire(1);
    }

    /** Attempts to consume permits atomically without blocking. */
    public synchronized boolean tryAcquire(int permits) {
        if (permits < 1 || permits > capacity) {
            throw new IllegalArgumentException("permits must be between 1 and capacity");
        }
        refill();
        if (availableTokens < permits) {
            return false;
        }
        availableTokens -= permits;
        return true;
    }

    /** Returns the whole tokens currently available without consuming any. */
    public synchronized int availableTokens() {
        refill();
        return (int) availableTokens;
    }

    private void refill() {
        long now = nanoTime.getAsLong();
        // An injected clock can move backward; never mint tokens or roll back our watermark.
        if (now <= lastRefillNanos) {
            return;
        }
        long elapsedNanos = now - lastRefillNanos;
        // Saturate on unexpected subtraction overflow (e.g., a clock discontinuity).
        double elapsedSeconds = elapsedNanos >= 0
                ? elapsedNanos / NANOS_PER_SECOND
                : Double.POSITIVE_INFINITY;
        availableTokens = Math.min(capacity, availableTokens + elapsedSeconds * tokensPerSecond);
        lastRefillNanos = now;
    }
}
