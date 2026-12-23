import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/** Self-contained tests: run with javac/java, without JUnit or network access. */
public final class TokenBucketRateLimiterTest {
    private static final long SECOND = 1_000_000_000L;
    private int checks;

    public static void main(String[] args) throws Exception {
        TokenBucketRateLimiterTest suite = new TokenBucketRateLimiterTest();
        suite.testCapacityAndExhaustion();
        suite.testDeterministicRefillAndFractionalTokens();
        suite.testCapacityCapAndBackwardClock();
        suite.testAtomicMultiPermitAcquisition();
        suite.testInvalidInput();
        suite.testConcurrentRequestsNeverOverspend();
        System.out.println("PASS: " + suite.checks + " token-bucket assertions");
    }

    private void check(boolean value, String message) {
        checks++;
        if (!value) throw new AssertionError(message);
    }

    private void testCapacityAndExhaustion() {
        AtomicLong time = new AtomicLong(0L);
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(2, 1.0, time::get);
        check(bucket.availableTokens() == 2, "initial capacity");
        check(bucket.tryAcquire(), "first request allowed");
        check(bucket.tryAcquire(), "second request allowed");
        check(!bucket.tryAcquire(), "exhausted request denied");
        check(bucket.availableTokens() == 0, "exhausted capacity remains zero");
    }

    private void testDeterministicRefillAndFractionalTokens() {
        AtomicLong time = new AtomicLong(10 * SECOND);
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(2, 2.0, time::get);
        check(bucket.tryAcquire(2), "spend full bucket");
        time.addAndGet(250_000_000L);
        check(!bucket.tryAcquire(), "half a token cannot pay for one request");
        time.addAndGet(250_000_000L);
        check(bucket.tryAcquire(), "two half-token refills add up");
        check(!bucket.tryAcquire(), "refilled token is consumed exactly once");
        time.addAndGet(SECOND);
        check(bucket.availableTokens() == 2, "one second fills two tokens");
    }

    private void testCapacityCapAndBackwardClock() {
        AtomicLong time = new AtomicLong(SECOND);
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(3, 1.0, time::get);
        check(bucket.tryAcquire(3), "spend capacity");
        time.addAndGet(10 * SECOND);
        check(bucket.availableTokens() == 3, "refill never exceeds capacity");
        check(bucket.tryAcquire(3), "spend refilled capacity");
        time.set(2 * SECOND);
        check(!bucket.tryAcquire(), "backwards clock does not add tokens");
        time.set(11 * SECOND);
        check(!bucket.tryAcquire(), "returning to watermark does not double-count");
        time.set(12 * SECOND);
        check(bucket.tryAcquire(), "new elapsed time refills normally");
    }

    private void testAtomicMultiPermitAcquisition() {
        AtomicLong time = new AtomicLong();
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(4, 1.0, time::get);
        check(bucket.tryAcquire(3), "consume multiple permits");
        check(!bucket.tryAcquire(2), "reject unaffordable request without partial consume");
        check(bucket.availableTokens() == 1, "failed multi-permit attempt leaves balance intact");
        check(bucket.tryAcquire(), "remaining single permit can be consumed");
    }

    private void testInvalidInput() {
        expectIllegalArgument(() -> new TokenBucketRateLimiter(0, 1), "zero capacity");
        expectIllegalArgument(() -> new TokenBucketRateLimiter(1, 0), "zero rate");
        expectIllegalArgument(() -> new TokenBucketRateLimiter(1, Double.NaN), "NaN rate");
        expectIllegalArgument(() -> new TokenBucketRateLimiter(1, Double.POSITIVE_INFINITY), "infinite rate");
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(2, 1, () -> 0L);
        expectIllegalArgument(() -> bucket.tryAcquire(0), "zero permits");
        expectIllegalArgument(() -> bucket.tryAcquire(3), "request exceeding capacity");
        checks++;
        try {
            new TokenBucketRateLimiter(1, 1, null);
            throw new AssertionError("null clock must be rejected");
        } catch (NullPointerException expected) { }
    }

    private void expectIllegalArgument(Runnable action, String message) {
        checks++;
        try {
            action.run();
            throw new AssertionError("must reject " + message);
        } catch (IllegalArgumentException expected) { }
    }

    private void testConcurrentRequestsNeverOverspend() throws Exception {
        TokenBucketRateLimiter bucket = new TokenBucketRateLimiter(5, 1, () -> 0L);
        ExecutorService pool = Executors.newFixedThreadPool(12);
        CountDownLatch start = new CountDownLatch(1);
        try {
            List<Future<Boolean>> outcomes = new ArrayList<>();
            for (int i = 0; i < 24; i++) {
                outcomes.add(pool.submit((Callable<Boolean>) () -> {
                    start.await();
                    return bucket.tryAcquire();
                }));
            }
            start.countDown();
            int allowed = 0;
            for (Future<Boolean> result : outcomes) {
                if (result.get(5, TimeUnit.SECONDS)) allowed++;
            }
            check(allowed == 5, "only capacity requests can pass concurrently");
            check(bucket.availableTokens() == 0, "concurrent requests cannot overspend");
        } finally {
            pool.shutdownNow();
        }
    }
}
