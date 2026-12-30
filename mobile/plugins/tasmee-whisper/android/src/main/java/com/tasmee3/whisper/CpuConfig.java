package com.tasmee3.whisper;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Picks a decode thread count from the device.
 */
final class CpuConfig {

    private static final String CPU_DIR = "/sys/devices/system/cpu";
    /** ggml stops scaling well past this, and the UI still needs a core. */
    private static final int MAX_THREADS = 8;
    private static final int MIN_THREADS = 2;

    private CpuConfig() {}

    static int decodeThreads() {
        int cores = Math.max(1, Runtime.getRuntime().availableProcessors());
        int fast = highPerformanceCores();
        int chosen = fast > 0 ? fast : cores;
        return Math.max(MIN_THREADS, Math.min(Math.min(MAX_THREADS, cores), chosen));
    }

    /** Counts cores whose maximum clock is above the slowest cluster's. */
    private static int highPerformanceCores() {
        List<Long> frequencies = new ArrayList<>();
        File[] entries = new File(CPU_DIR).listFiles();
        if (entries == null) {
            return 0;
        }
        for (File entry : entries) {
            if (!entry.getName().matches("cpu\\d+")) {
                continue;
            }
            File max = new File(entry, "cpufreq/cpuinfo_max_freq");
            if (!max.canRead()) {
                continue;
            }
            try {
                String value = new String(Files.readAllBytes(max.toPath()), StandardCharsets.UTF_8);
                frequencies.add(Long.parseLong(value.trim()));
            } catch (IOException | NumberFormatException ignored) {
                // core offline or the node is restricted; skip it
            }
        }
        if (frequencies.isEmpty()) {
            return 0;
        }
        long slowest = Collections.min(frequencies);
        int fast = 0;
        for (long frequency : frequencies) {
            if (frequency > slowest) {
                fast++;
            }
        }
        return fast;
    }
}
