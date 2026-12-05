package com.slokastudio.app;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.CRC32;
import java.util.zip.GZIPInputStream;

/** Pure slice reading and checking logic (no Android imports, tested on the host). */
final class SliceReader {

    static final int MAX_SLICE = 32 * 1024 * 1024;
    /** Upper bound on gunzipped output, so a bad blob cannot exhaust the heap. */
    static final int MAX_INFLATED = 64 * 1024 * 1024;
    private static final long MAX_CRC32 = 0xFFFFFFFFL;

    static final String NOT_FOUND = "NOT_FOUND";
    static final String SHORT_READ = "SHORT_READ";
    static final String CRC_MISMATCH = "CRC_MISMATCH";
    static final String NO_PERMISSION = "NO_PERMISSION";
    static final String UNSUPPORTED = "UNSUPPORTED";
    static final String BAD_RANGE = "BAD_RANGE";
    static final String IO = "IO";

    static final class SliceException extends Exception {

        final String code;

        SliceException(String code, String message) {
            super(message);
            this.code = code;
        }
    }

    /** Positional read with the contract of FileChannel.read(buffer, position). */
    interface PositionalSource {
        int read(ByteBuffer dst, long position) throws IOException;
    }

    static final class Digest {

        final String sha256;
        final long size;

        Digest(String sha256, long size) {
            this.sha256 = sha256;
            this.size = size;
        }
    }

    private SliceReader() {}

    /** A plain file name directly inside the chosen folder: no separators, no "." or "..". */
    static boolean isSafeName(String name) {
        return (
            name != null &&
            !name.isEmpty() &&
            !name.equals(".") &&
            !name.equals("..") &&
            name.indexOf('/') < 0 &&
            name.indexOf('\\') < 0 &&
            name.indexOf('\0') < 0
        );
    }

    /** Converts a JS number to a non-negative whole long; anything else is BAD_RANGE. */
    static long wholeNumber(Object value, String field) throws SliceException {
        if (value instanceof Integer || value instanceof Long) {
            long n = ((Number) value).longValue();
            if (n >= 0) return n;
        } else if (value instanceof Number) {
            double d = ((Number) value).doubleValue();
            // 2^53: the largest range in which a JS number is exact.
            if (d >= 0 && d <= 9007199254740992.0 && d == Math.floor(d)) return (long) d;
        }
        throw new SliceException(BAD_RANGE, field + " must be a non-negative integer");
    }

    static long crcValue(Object value) throws SliceException {
        long crc = wholeNumber(value, "crc32");
        if (crc > MAX_CRC32) throw new SliceException(BAD_RANGE, "crc32 is not an unsigned 32-bit integer");
        return crc;
    }

    static void checkRange(long offset, long length, long size) throws SliceException {
        // "offset > size - length" cannot overflow, unlike "offset + length > size".
        if (offset < 0 || length < 0 || length > MAX_SLICE || length > size || offset > size - length) {
            throw new SliceException(BAD_RANGE, "bad range: offset " + offset + ", length " + length + ", size " + size);
        }
    }

    /** Reads exactly length bytes at offset, looping over partial reads. */
    static byte[] readFully(PositionalSource source, long offset, int length) throws IOException, SliceException {
        byte[] out = new byte[length];
        ByteBuffer buffer = ByteBuffer.wrap(out);
        int stalls = 0;
        while (buffer.hasRemaining()) {
            int n = source.read(buffer, offset + buffer.position());
            if (n < 0 || (n == 0 && ++stalls > 100)) {
                throw new SliceException(SHORT_READ, "got " + buffer.position() + " of " + length + " bytes");
            }
            if (n > 0) stalls = 0;
        }
        return out;
    }

    /** Checks the CRC32 of the stored bytes (if given), then gunzips (if asked). */
    static byte[] decode(byte[] stored, Long crc32, boolean gunzip) throws SliceException {
        if (crc32 != null) {
            CRC32 crc = new CRC32();
            crc.update(stored);
            if (crc.getValue() != crc32) {
                throw new SliceException(CRC_MISMATCH, "crc32 is " + crc.getValue() + ", expected " + crc32);
            }
        }
        return gunzip ? gunzip(stored, MAX_INFLATED) : stored;
    }

    static byte[] gunzip(byte[] data, int limit) throws SliceException {
        try (GZIPInputStream in = new GZIPInputStream(new ByteArrayInputStream(data))) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] chunk = new byte[64 * 1024];
            int n;
            while ((n = in.read(chunk)) != -1) {
                if (n > limit - out.size()) throw new SliceException(IO, "gzip output exceeds " + limit + " bytes");
                out.write(chunk, 0, n);
            }
            return out.toByteArray();
        } catch (IOException e) {
            throw new SliceException(IO, "gzip: " + e.getMessage());
        }
    }

    /** Strict UTF-8: invalid bytes are an error, never silently replaced. */
    static String utf8(byte[] data) throws SliceException {
        try {
            return StandardCharsets.UTF_8
                .newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(data))
                .toString();
        } catch (CharacterCodingException e) {
            throw new SliceException(IO, "data is not valid UTF-8");
        }
    }

    /** Streams the input to its end. The caller closes the stream. */
    static Digest sha256(InputStream in) throws IOException {
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
        byte[] chunk = new byte[256 * 1024];
        long size = 0;
        int n;
        while ((n = in.read(chunk)) != -1) {
            digest.update(chunk, 0, n);
            size += n;
        }
        StringBuilder hex = new StringBuilder(64);
        for (byte b : digest.digest()) {
            hex.append(Character.forDigit((b >> 4) & 0xF, 16)).append(Character.forDigit(b & 0xF, 16));
        }
        return new Digest(hex.toString(), size);
    }
}
