package com.slokastudio.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.UriPermission;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Base64;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.nio.channels.FileChannel;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

/** Read-only access to the data folder the user picked through the Storage Access Framework. */
@CapacitorPlugin(name = "SlokaData")
public class SlokaDataPlugin extends Plugin {

    private static final String PREFS = "SlokaData";
    private static final String KEY_TREE = "treeUri";
    private static final String KEY_NAME = "folderName";

    private static final class Entry {

        final Uri uri;
        /** -1 when the provider does not report a size. */
        final long size;

        Entry(Uri uri, long size) {
            this.uri = uri;
            this.size = size;
        }
    }

    /** One listing of one tree; never modified after construction. */
    private static final class Listing {

        final Uri tree;
        final Map<String, Entry> files;

        Listing(Uri tree, Map<String, Entry> files) {
            this.tree = tree;
            this.files = Collections.unmodifiableMap(files);
        }
    }

    private interface Task {
        void run() throws Exception;
    }

    private final ExecutorService reads = Executors.newSingleThreadExecutor();
    // Hashing a whole pack is slow; it must not hold up verse reads.
    private final ExecutorService hashes = Executors.newSingleThreadExecutor();
    private volatile Listing listing;

    @Override
    protected void handleOnDestroy() {
        reads.shutdown();
        hashes.shutdown();
    }

    // Plugin methods

    @PluginMethod
    public void pickFolder(PluginCall call) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(call, intent, "folderPicked");
        } catch (ActivityNotFoundException e) {
            call.resolve(state("unsupported", null));
        }
    }

    /** Resolves with the new folder state; after a cancel, with the unchanged current state. */
    @ActivityCallback
    private void folderPicked(PluginCall call, ActivityResult result) {
        Intent data = result.getData();
        Uri picked = result.getResultCode() == Activity.RESULT_OK && data != null ? data.getData() : null;
        run(reads, call, () -> {
            // The grant is saved even if the call was lost with a recreated activity.
            if (picked != null) adopt(picked);
            JSObject current = folderState();
            if (call != null) call.resolve(current);
        });
    }

    @PluginMethod
    public void getFolder(PluginCall call) {
        run(reads, call, () -> call.resolve(folderState()));
    }

    @PluginMethod
    public void list(PluginCall call) {
        run(reads, call, () -> {
            listing = null;
            Uri tree = requireTree();
            JSArray files = new JSArray();
            for (Map.Entry<String, Entry> file : loadListing(tree).files.entrySet()) {
                long size = file.getValue().size;
                if (size < 0) size = statSize(file.getValue().uri);
                JSObject item = new JSObject();
                item.put("name", file.getKey());
                item.put("size", size);
                files.put(item);
            }
            JSObject out = new JSObject();
            out.put("files", files);
            call.resolve(out);
        });
    }

    @PluginMethod
    public void readSlice(PluginCall call) {
        run(reads, call, () -> {
            String name = requireName(call);
            // PluginCall.getLong ignores small numbers (parsed as Integer), so convert here.
            JSONObject args = call.getData();
            long offset = SliceReader.wholeNumber(args.opt("offset"), "offset");
            long length = SliceReader.wholeNumber(args.opt("length"), "length");
            Long crc32 = args.isNull("crc32") ? null : SliceReader.crcValue(args.opt("crc32"));
            boolean gzip = Boolean.TRUE.equals(call.getBoolean("gzip", false));
            boolean text = gzip || Boolean.TRUE.equals(call.getBoolean("text", false));

            byte[] stored = readStored(findFile(requireTree(), name), offset, length);
            byte[] bytes = SliceReader.decode(stored, crc32, gzip);
            JSObject out = new JSObject();
            out.put("data", text ? SliceReader.utf8(bytes) : Base64.encodeToString(bytes, Base64.NO_WRAP));
            call.resolve(out);
        });
    }

    @PluginMethod
    public void hashFile(PluginCall call) {
        run(hashes, call, () -> {
            Entry file = findFile(requireTree(), requireName(call));
            try (InputStream in = resolver().openInputStream(file.uri)) {
                if (in == null) throw new IOException("provider returned no stream");
                SliceReader.Digest digest = SliceReader.sha256(in);
                JSObject out = new JSObject();
                out.put("sha256", digest.sha256);
                out.put("size", digest.size);
                call.resolve(out);
            }
        });
    }

    // Error handling

    private void run(ExecutorService executor, PluginCall call, Task task) {
        executor.execute(() -> {
            try {
                task.run();
            } catch (SliceReader.SliceException e) {
                reject(call, e.getMessage(), e.code);
            } catch (SecurityException e) {
                reject(call, "no permission to read the data folder", SliceReader.NO_PERMISSION);
            } catch (FileNotFoundException e) {
                listing = null;
                reject(call, "file or folder not found: " + e.getMessage(), SliceReader.NOT_FOUND);
            } catch (UnsupportedOperationException e) {
                reject(call, "not supported by this storage provider: " + e.getMessage(), SliceReader.UNSUPPORTED);
            } catch (Exception e) {
                reject(call, String.valueOf(e.getMessage()), SliceReader.IO);
            } catch (OutOfMemoryError e) {
                reject(call, "not enough memory for this read", SliceReader.IO);
            }
        });
    }

    private static void reject(PluginCall call, String message, String code) {
        if (call != null) call.reject(message, code);
    }

    // Folder and grant

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private ContentResolver resolver() {
        return getContext().getContentResolver();
    }

    private Uri storedTree() {
        String stored = prefs().getString(KEY_TREE, null);
        return stored == null ? null : Uri.parse(stored);
    }

    private boolean hasReadGrant(Uri tree) {
        for (UriPermission permission : resolver().getPersistedUriPermissions()) {
            if (permission.isReadPermission() && permission.getUri().equals(tree)) return true;
        }
        return false;
    }

    private Uri requireTree() throws SliceReader.SliceException {
        Uri tree = storedTree();
        if (tree == null || !hasReadGrant(tree)) {
            throw new SliceReader.SliceException(SliceReader.NO_PERMISSION, "no readable data folder is selected");
        }
        return tree;
    }

    private void adopt(Uri tree) {
        resolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        Uri old = storedTree();
        listing = null;
        // The name is kept so a lost folder can still be named on the setup screen.
        prefs().edit().putString(KEY_TREE, tree.toString()).putString(KEY_NAME, queryFolderName(tree)).apply();
        if (old != null && !old.equals(tree)) {
            try {
                resolver().releasePersistableUriPermission(old, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (SecurityException ignored) {
                // The old grant was already gone.
            }
        }
    }

    /** The folder's display name, or null if it cannot be queried as a directory. */
    private String queryFolderName(Uri tree) {
        try {
            Uri folder = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
            String[] columns = { Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE };
            try (Cursor cursor = resolver().query(folder, columns, null, null, null)) {
                if (cursor == null || !cursor.moveToFirst() || !Document.MIME_TYPE_DIR.equals(cursor.getString(1))) {
                    return null;
                }
                return cursor.getString(0);
            }
        } catch (RuntimeException e) {
            return null;
        }
    }

    private JSObject folderState() {
        Uri tree = storedTree();
        if (tree == null) return state("none", null);
        String name = hasReadGrant(tree) ? queryFolderName(tree) : null;
        return name != null ? state("ok", name) : state("lost", prefs().getString(KEY_NAME, null));
    }

    private static JSObject state(String state, String name) {
        JSObject out = new JSObject();
        out.put("state", state);
        if (name != null) out.put("name", name);
        return out;
    }

    // Files

    private static String requireName(PluginCall call) throws SliceReader.SliceException {
        String name = call.getString("name");
        if (!SliceReader.isSafeName(name)) {
            throw new SliceReader.SliceException(SliceReader.NOT_FOUND, "not a file name in the data folder: " + name);
        }
        return name;
    }

    private Listing loadListing(Uri tree) throws IOException {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
        String[] columns = {
            Document.COLUMN_DOCUMENT_ID,
            Document.COLUMN_DISPLAY_NAME,
            Document.COLUMN_MIME_TYPE,
            Document.COLUMN_SIZE
        };
        Map<String, Entry> files = new LinkedHashMap<>();
        try (Cursor cursor = resolver().query(children, columns, null, null, null)) {
            if (cursor == null) throw new IOException("the storage provider did not list the folder");
            while (cursor.moveToNext()) {
                String name = cursor.getString(1);
                if (Document.MIME_TYPE_DIR.equals(cursor.getString(2)) || !SliceReader.isSafeName(name)) continue;
                Uri uri = DocumentsContract.buildDocumentUriUsingTree(tree, cursor.getString(0));
                files.put(name, new Entry(uri, cursor.isNull(3) ? -1 : cursor.getLong(3)));
            }
        }
        Listing loaded = new Listing(tree, files);
        listing = loaded;
        return loaded;
    }

    private Entry findFile(Uri tree, String name) throws IOException, SliceReader.SliceException {
        Listing current = listing;
        if (current == null || !current.tree.equals(tree)) current = loadListing(tree);
        Entry file = current.files.get(name);
        if (file == null) {
            throw new SliceReader.SliceException(SliceReader.NOT_FOUND, "file not in the data folder: " + name);
        }
        return file;
    }

    private ParcelFileDescriptor open(Uri uri) throws IOException {
        ParcelFileDescriptor descriptor = resolver().openFileDescriptor(uri, "r");
        if (descriptor == null) throw new IOException("provider returned no file descriptor");
        return descriptor;
    }

    private long statSize(Uri uri) throws IOException {
        try (ParcelFileDescriptor descriptor = open(uri)) {
            return descriptor.getStatSize();
        }
    }

    private byte[] readStored(Entry file, long offset, long length) throws IOException, SliceReader.SliceException {
        // Closed in reverse order: channel, stream, then the descriptor that owns the fd.
        try (
            ParcelFileDescriptor descriptor = open(file.uri);
            FileInputStream stream = new FileInputStream(descriptor.getFileDescriptor());
            FileChannel channel = stream.getChannel()
        ) {
            // A pipe or socket from a non-local provider has no size and cannot seek.
            if (descriptor.getStatSize() < 0) {
                throw new SliceReader.SliceException(SliceReader.UNSUPPORTED, "this folder does not give seekable files");
            }
            SliceReader.checkRange(offset, length, channel.size());
            return SliceReader.readFully(channel::read, offset, (int) length);
        }
    }
}
