package cl.gassalert.app;

import java.net.URI;

public final class ConnectionRules {
    private ConnectionRules() {}
    public static String baseUrl(String input) throws Exception {
        String value = input.trim();
        if (value.length() > 2048) throw new Exception("Dirección demasiado larga");
        URI uri = new URI(value);
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null ||
            uri.getRawUserInfo() != null || uri.getRawQuery() != null || uri.getRawFragment() != null) {
            throw new Exception("Usa una dirección HTTPS válida, sin usuario ni parámetros");
        }
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        return value;
    }
    public static void token(String token) throws Exception {
        if (!token.matches("[A-Za-z0-9_-]{32,256}")) throw new Exception("Revisa la clave de administrador");
    }
    public static void route(String method, String path) throws Exception {
        boolean read = method.equals("GET") && path.equals("/api/v1/devices");
        boolean write = method.equals("POST") && (path.equals("/api/v1/devices") ||
            path.matches("/api/v1/devices/[a-z0-9][a-z0-9-]{0,31}/(settings|replace)"));
        if (!read && !write) throw new Exception("Operación no disponible");
    }
}
