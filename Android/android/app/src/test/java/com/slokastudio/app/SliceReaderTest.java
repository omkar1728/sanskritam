package com.slokastudio.app;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.zip.CRC32;
import java.util.zip.GZIPOutputStream;
import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

/** All bytes here are synthetic fixtures. */
public class SliceReaderTest {

    private interface Action {
        void run() throws Exception;
    }

    @Rule
    public final TemporaryFolder folder = new TemporaryFolder();

    private final byte[] content = new byte[300_000];
    private RandomAccessFile file;
    private FileChannel channel;

    @Before
    public void setUp() throws IOException {
        for (int i = 0; i < content.length; i++) content[i] = (byte) (i * 31 + i / 251);
        File path = folder.newFile("fixture.bin");
        try (FileOutputStream out = new FileOutputStream(path)) {
            out.write(content);
        }
        file = new RandomAccessFile(path, "r");
        channel = file.getChannel();
    }

    @After
    public void tearDown() throws IOException {
        file.close();
    }

    private byte[] slice(long offset, int length) throws Exception {
        SliceReader.checkRange(offset, length, channel.size());
        return SliceReader.readFully(channel::read, offset, length);
    }

    private byte[] expected(int offset, int length) {
        return Arrays.copyOfRange(content, offset, offset + length);
    }

    private static void assertCode(String code, Action action) {
        try {
            action.run();
            fail("expected " + code);
        } catch (SliceReader.SliceException e) {
            assertEquals(code, e.code);
        } catch (Exception e) {
            throw new AssertionError(e);
        }
    }

    private static long crc(byte[] data) {
        CRC32 crc = new CRC32();
        crc.update(data);
        return crc.getValue();
    }

    private static byte[] gzip(byte[] data) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (GZIPOutputStream gz = new GZIPOutputStream(out)) {
            gz.write(data);
        }
        return out.toByteArray();
    }

    @Test
    public void readsFirstSlice() throws Exception {
        assertArrayEquals(expected(0, 100), slice(0, 100));
    }

    @Test
    public void readsLastSlice() throws Exception {
        assertArrayEquals(expected(content.length - 100, 100), slice(content.length - 100, 100));
    }

    @Test
    public void readsAtBoundaries() throws Exception {
        assertArrayEquals(content, slice(0, content.length));
        assertArrayEquals(expected(content.length - 1, 1), slice(content.length - 1, 1));
        assertArrayEquals(new byte[0], slice(content.length, 0));
        assertArrayEquals(expected(65_535, 2), slice(65_535, 2));
        SliceReader.checkRange(0, SliceReader.MAX_SLICE, SliceReader.MAX_SLICE);
        // Offsets above 2^31 must not be truncated.
        SliceReader.checkRange(3_000_000_000L, 10, 3_000_000_010L);
    }

    @Test
    public void loopsOverPartialReads() throws Exception {
        SliceReader.PositionalSource sevenAtATime = (dst, position) -> {
            int n = Math.min(7, dst.remaining());
            dst.put(content, (int) position, n);
            return n;
        };
        assertArrayEquals(expected(11, 1000), SliceReader.readFully(sevenAtATime, 11, 1000));
    }

    @Test
    public void shortReadWhenFileEndsEarly() {
        assertCode("SHORT_READ", () -> SliceReader.readFully(channel::read, content.length - 10, 11));
        assertCode("SHORT_READ", () -> SliceReader.readFully(channel::read, content.length + 5, 1));
        assertCode("SHORT_READ", () -> SliceReader.readFully((ByteBuffer dst, long position) -> 0, 0, 1));
    }

    @Test
    public void rejectsBadRanges() {
        long size = content.length;
        long[][] bad = {
            { -1, 1 },
            { 0, -1 },
            { 0, size + 1 },
            { size, 1 },
            { size + 1, 0 },
            { size - 10, 11 },
            { Long.MAX_VALUE, 1 }
        };
        for (long[] range : bad) assertCode("BAD_RANGE", () -> SliceReader.checkRange(range[0], range[1], size));
        assertCode("BAD_RANGE", () -> SliceReader.checkRange(0, SliceReader.MAX_SLICE + 1L, Long.MAX_VALUE));
    }

    @Test
    public void convertsJsNumbers() throws Exception {
        assertEquals(5L, SliceReader.wholeNumber(5, "offset"));
        assertEquals(3_000_000_000L, SliceReader.wholeNumber(3_000_000_000L, "offset"));
        assertEquals(5L, SliceReader.wholeNumber(5.0, "offset"));
        assertEquals(0xFFFFFFFFL, SliceReader.crcValue(0xFFFFFFFFL));
        for (Object bad : new Object[] { null, "5", -1, 1.5, Double.NaN, Double.POSITIVE_INFINITY }) {
            assertCode("BAD_RANGE", () -> SliceReader.wholeNumber(bad, "offset"));
        }
        assertCode("BAD_RANGE", () -> SliceReader.crcValue(0x1_0000_0000L));
    }

    @Test
    public void acceptsMatchingCrcIncludingHighBit() throws Exception {
        byte[] data = "123456789".getBytes(StandardCharsets.US_ASCII);
        // Standard CRC-32 check value; above Integer.MAX_VALUE.
        assertArrayEquals(data, SliceReader.decode(data, 0xCBF43926L, false));
        assertArrayEquals(data, SliceReader.decode(data, null, false));
    }

    @Test
    public void rejectsCrcMismatch() throws Exception {
        byte[] data = slice(100, 1000);
        long good = crc(data);
        data[500] ^= 1;
        assertCode("CRC_MISMATCH", () -> SliceReader.decode(data, good, false));
    }

    @Test
    public void checksCrcOnStoredBytesThenGunzips() throws Exception {
        byte[] plain = "FIXTURE अ आ इ {\"k\":1}".getBytes(StandardCharsets.UTF_8);
        byte[] stored = gzip(plain);
        assertArrayEquals(plain, SliceReader.decode(stored, crc(stored), true));
        assertEquals("FIXTURE अ आ इ {\"k\":1}", SliceReader.utf8(SliceReader.decode(stored, null, true)));
        assertCode("CRC_MISMATCH", () -> SliceReader.decode(stored, crc(plain), true));
        assertArrayEquals(content, SliceReader.decode(gzip(content), null, true));
    }

    @Test
    public void rejectsBadGzipAndOversizeOutput() throws Exception {
        assertCode("IO", () -> SliceReader.decode(new byte[] { 1, 2, 3, 4 }, null, true));
        byte[] stored = gzip(content);
        assertCode("IO", () -> SliceReader.decode(Arrays.copyOf(stored, stored.length - 5), null, true));
        assertCode("IO", () -> SliceReader.gunzip(stored, content.length - 1));
        assertEquals(content.length, SliceReader.gunzip(stored, content.length).length);
    }

    @Test
    public void rejectsInvalidUtf8() {
        assertCode("IO", () -> SliceReader.utf8(new byte[] { (byte) 0xC3, 0x28 }));
    }

    @Test
    public void hashesStream() throws Exception {
        SliceReader.Digest digest = SliceReader.sha256(new ByteArrayInputStream("abc".getBytes(StandardCharsets.US_ASCII)));
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", digest.sha256);
        assertEquals(3, digest.size);
        assertEquals(content.length, SliceReader.sha256(new ByteArrayInputStream(content)).size);
    }

    @Test
    public void rejectsPathLikeNames() {
        assertTrue(SliceReader.isSafeName("manifest.json"));
        assertTrue(SliceReader.isSafeName("pack-0001-abcd1234.slpk"));
        for (String bad : new String[] { null, "", ".", "..", "a/b", "../x", "/abs", "a\\b", "a\0b" }) {
            assertFalse(SliceReader.isSafeName(bad));
        }
    }
}
