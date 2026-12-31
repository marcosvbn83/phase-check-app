package app.phasecheck;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.view.View;
import android.graphics.Rect;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.webkit.WebViewAssetLoader;

import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final int PICK = 7;
    private WebView web;
    private ValueCallback<Uri[]> pending;
    private final ExecutorService pool = Executors.newFixedThreadPool(4);

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setTextZoom(100);

        final WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return assets.shouldInterceptRequest(request.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if (HOST.equals(u.getHost())) return false;
                // Sources and the release page open in the browser.
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (ActivityNotFoundException ignored) { }
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (pending != null) pending.onReceiveValue(null);
                pending = callback;
                boolean images = false;
                for (String t : params.getAcceptTypes()) if (t != null && t.startsWith("image/")) images = true;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType(images ? "image/*" : "*/*");
                try {
                    startActivityForResult(i, PICK);
                } catch (ActivityNotFoundException e) {
                    pending = null;
                    return false;
                }
                return true;
            }
        });

        web.addJavascriptInterface(new Bridge(), "Native");
        if (state != null) web.restoreState(state);
        else web.loadUrl("https://" + HOST + "/assets/www/index.html");
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK || pending == null) return;
        Uri[] picked = null;
        if (result == RESULT_OK && data != null && data.getData() != null) picked = new Uri[]{data.getData()};
        pending.onReceiveValue(picked);
        pending = null;
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        pool.shutdownNow();
        super.onDestroy();
    }

    private void reply(String id, boolean ok, String body) {
        final String js = "window.__nat(" + JSONObject.quote(id) + "," + ok + "," + JSONObject.quote(body == null ? "" : body) + ")";
        runOnUiThread(() -> { if (web != null) web.evaluateJavascript(js, null); });
    }

    private static String read(InputStream in) throws Exception {
        if (in == null) return "";
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toString(StandardCharsets.UTF_8.name());
    }

    /** What the page can ask the phone to do. */
    private class Bridge {
        @JavascriptInterface
        public String info() {
            try {
                return new JSONObject()
                        .put("build", BuildConfig.VERSION_CODE)
                        .put("name", BuildConfig.VERSION_NAME)
                        .put("date", BuildConfig.BUILT_AT)
                        .put("sha", BuildConfig.GIT_SHA)
                        .toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        /** Match the status bar to the app bar of the current theme. */
        @JavascriptInterface
        public void bar(final String hex, final boolean light) {
            runOnUiThread(() -> {
                try {
                    getWindow().setStatusBarColor(Color.parseColor(hex));
                    View v = getWindow().getDecorView();
                    int f = v.getSystemUiVisibility();
                    v.setSystemUiVisibility(light ? (f | View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR) : (f & ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR));
                } catch (Exception ignored) { }
            });
        }

        /** Fetch a price page. Only https is allowed. */
        @JavascriptInterface
        public void get(final String id, final String url) {
            pool.execute(() -> {
                HttpURLConnection c = null;
                try {
                    if (!url.startsWith("https://")) throw new IllegalArgumentException("Only https is allowed");
                    c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(20000);
                    // Wikimedia asks apps to name themselves; other sites get a browser-like agent.
                    String host = new URL(url).getHost();
                    c.setRequestProperty("User-Agent", host.endsWith("wikidata.org") || host.endsWith("wikimedia.org")
                            ? "PhaseCheck/1.0 (personal study app; https://github.com/marcosvbn83/phase-check-app)"
                            : "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36");
                    c.setRequestProperty("Accept", "application/json,text/plain,*/*");
                    int code = c.getResponseCode();
                    boolean ok = code >= 200 && code < 300;
                    String body = read(ok ? c.getInputStream() : c.getErrorStream());
                    reply(id, ok, ok ? body : "HTTP " + code);
                } catch (Exception e) {
                    reply(id, false, String.valueOf(e.getMessage()));
                } finally {
                    if (c != null) c.disconnect();
                }
            });
        }

        /** Send a data-problem report. Only to the project's Supabase table, nowhere else. */
        @JavascriptInterface
        public void post(final String id, final String url, final String body, final String headers) {
            pool.execute(() -> {
                HttpURLConnection c = null;
                try {
                    URL u = new URL(url);
                    if (!"https".equals(u.getProtocol()) || !u.getHost().endsWith(".supabase.co"))
                        throw new IllegalArgumentException("Reports can only go to the app's own database");
                    if (body.length() > 2000) throw new IllegalArgumentException("Report too long");
                    c = (HttpURLConnection) u.openConnection();
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(20000);
                    c.setRequestMethod("POST");
                    c.setDoOutput(true);
                    JSONObject h = new JSONObject(headers);
                    java.util.Iterator<String> it = h.keys();
                    while (it.hasNext()) { String k = it.next(); c.setRequestProperty(k, h.getString(k)); }
                    try (java.io.OutputStream o = c.getOutputStream()) {
                        o.write(body.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    }
                    int code = c.getResponseCode();
                    reply(id, code >= 200 && code < 300, "HTTP " + code);
                } catch (Exception e) {
                    reply(id, false, String.valueOf(e.getMessage()));
                } finally {
                    if (c != null) c.disconnect();
                }
            });
        }

        /** Read the text in an image, on the phone. Returns lines with their position. */
        @JavascriptInterface
        public void ocr(final String id, final String base64) {
            pool.execute(() -> {
                try {
                    byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                    Bitmap bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                    if (bmp == null) { reply(id, false, "This image could not be opened"); return; }
                    InputImage img = InputImage.fromBitmap(bmp, 0);
                    TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
                            .process(img)
                            .addOnSuccessListener(text -> {
                                try {
                                    JSONArray a = new JSONArray();
                                    for (Text.TextBlock b : text.getTextBlocks()) {
                                        for (Text.Line l : b.getLines()) {
                                            Rect r = l.getBoundingBox();
                                            JSONObject o = new JSONObject().put("s", l.getText());
                                            o.put("x", r == null ? 0 : r.left).put("y", r == null ? 0 : r.top).put("h", r == null ? 0 : r.height());
                                            a.put(o);
                                        }
                                    }
                                    reply(id, true, a.toString());
                                } catch (Exception e) {
                                    reply(id, false, String.valueOf(e.getMessage()));
                                }
                            })
                            .addOnFailureListener(e -> reply(id, false, "Text recognition failed: " + e.getMessage()));
                } catch (Exception e) {
                    reply(id, false, String.valueOf(e.getMessage()));
                }
            });
        }
    }
}
