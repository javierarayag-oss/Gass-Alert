package cl.gassalert.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import java.net.URL;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private WebView web;
    private PrivateConnection connection;
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private boolean destroyed;

    @Override @SuppressLint("SetJavaScriptEnabled")
    public void onCreate(Bundle state) {
        super.onCreate(state);
        connection = new PrivateConnection(this);
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) { return true; }
        });
        web.addJavascriptInterface(new Bridge(), "GassAndroid");
        // WebView padding does not keep HTML out of the system bars. Resize it
        // inside a native container, including when Android 15 enforces edge-to-edge.
        FrameLayout safeArea = new FrameLayout(this);
        safeArea.setBackgroundColor(Color.WHITE);
        safeArea.addView(web, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(false);
        }
        safeArea.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            }
            int left = insets.getSystemWindowInsetLeft();
            int top = insets.getSystemWindowInsetTop();
            int right = insets.getSystemWindowInsetRight();
            int bottom = insets.getSystemWindowInsetBottom();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P && insets.getDisplayCutout() != null) {
                left = Math.max(left, insets.getDisplayCutout().getSafeInsetLeft());
                top = Math.max(top, insets.getDisplayCutout().getSafeInsetTop());
                right = Math.max(right, insets.getDisplayCutout().getSafeInsetRight());
                bottom = Math.max(bottom, insets.getDisplayCutout().getSafeInsetBottom());
            }
            view.setPadding(left, top, right, bottom);
            WindowInsets remaining = insets.consumeSystemWindowInsets();
            return Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                    ? remaining.consumeDisplayCutout() : remaining;
        });
        setContentView(safeArea);
        safeArea.requestApplyInsets();
        web.loadUrl("file:///android_asset/index.html");
    }

    private JSONObject api(String base, String token, String method, String path, JSONObject body) throws Exception {
        ConnectionRules.route(method, path);
        HttpsURLConnection request = (HttpsURLConnection) new URL(base + path).openConnection();
        try {
            request.setInstanceFollowRedirects(false);
            request.setConnectTimeout(10000); request.setReadTimeout(10000);
            request.setRequestMethod(method);
            request.setRequestProperty("Authorization", "Bearer " + token);
            request.setRequestProperty("Accept", "application/json");
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                if (bytes.length > 16384) throw new Exception("Configuración demasiado grande");
                request.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                request.setDoOutput(true); request.setFixedLengthStreamingMode(bytes.length);
                try (java.io.OutputStream output = request.getOutputStream()) { output.write(bytes); }
            }
            int status = request.getResponseCode();
            InputStream stream = status >= 200 && status < 300 ? request.getInputStream() : request.getErrorStream();
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            if (stream != null) try (InputStream in = stream) {
                byte[] buffer = new byte[4096]; int n;
                while ((n = in.read(buffer)) != -1) {
                    if (output.size() + n > 262144) throw new Exception("Respuesta demasiado grande");
                    output.write(buffer, 0, n);
                }
            }
            JSONObject result;
            try { result = new JSONObject(output.toString(StandardCharsets.UTF_8.name())); }
            catch (Exception ignored) { throw new Exception("El servidor no devolvió datos de Gass Alert (HTTP " + status + ")"); }
            if (status < 200 || status >= 300) throw new Exception(result.optString("error", "Error HTTP " + status));
            return result;
        } finally { request.disconnect(); }
    }

    private final class Bridge {
        @JavascriptInterface public void call(String raw) {
            if (raw.length() > 20000) return;
            work.execute(() -> {
                JSONObject reply = new JSONObject();
                try {
                    JSONObject input = new JSONObject(raw);
                    reply.put("id", input.getString("id"));
                    String action = input.getString("action");
                    JSONObject data = new JSONObject();
                    if (action.equals("info")) {
                        JSONObject saved = connection.read();
                        data.put("configured", saved != null).put("url", saved == null ? "" : saved.getString("url"));
                    } else if (action.equals("connect")) {
                        String base = ConnectionRules.baseUrl(input.getString("url"));
                        String token = input.getString("token"); ConnectionRules.token(token);
                        data = api(base, token, "GET", "/api/v1/devices", null);
                        connection.save(base, token);
                    } else if (action.equals("disconnect")) {
                        connection.clear(); data.put("configured", false);
                    } else if (action.equals("api")) {
                        JSONObject saved = connection.read();
                        if (saved == null) throw new Exception("Primero configura tu servidor");
                        data = api(saved.getString("url"), saved.getString("token"), input.getString("method"),
                                   input.getString("path"), input.optJSONObject("body"));
                    } else throw new Exception("Operación no disponible");
                    reply.put("ok", true).put("data", data);
                } catch (Exception exc) {
                    try { reply.put("ok", false).put("error", exc.getMessage() == null ? "No se pudo conectar" : exc.getMessage()); }
                    catch (Exception ignored) { return; }
                }
                final String payload = reply.toString();
                runOnUiThread(() -> { if (!destroyed) web.evaluateJavascript("window.GassNativeReply(" + payload + ")", null); });
            });
        }
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("window.GassApp.back()", handled -> { if (!"true".equals(handled)) finish(); });
    }
    @Override public void onDestroy() {
        destroyed = true; work.shutdownNow(); web.removeJavascriptInterface("GassAndroid"); web.destroy();
        super.onDestroy();
    }
}
