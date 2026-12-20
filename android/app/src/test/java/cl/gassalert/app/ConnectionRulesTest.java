package cl.gassalert.app;
import org.junit.Test;
import static org.junit.Assert.*;

public class ConnectionRulesTest {
    @Test public void acceptsHttpsAndNormalizesSlash() throws Exception {
        assertEquals("https://gas.example.com", ConnectionRules.baseUrl(" https://gas.example.com/ "));
        ConnectionRules.route("GET", "/api/v1/devices");
        ConnectionRules.route("POST", "/api/v1/devices/gas-01/settings");
    }
    @Test public void refusesUnsafeUrls() {
        for (String url : new String[]{"http://gas.example.com", "file:///tmp/a", "https://user:pass@gas.example.com", "https://gas.example.com/?token=abc", "https://gas.example.com/#a"}) {
            assertThrows(Exception.class, () -> ConnectionRules.baseUrl(url));
        }
    }
    @Test public void refusesOtherRoutes() {
        assertThrows(Exception.class, () -> ConnectionRules.route("GET", "/../config.json"));
        assertThrows(Exception.class, () -> ConnectionRules.route("POST", "/api/v1/devices/a/../settings"));
    }
    @Test public void refusesInvalidTokenHeaders() {
        assertThrows(Exception.class, () -> ConnectionRules.token("short"));
        assertThrows(Exception.class, () -> ConnectionRules.token("a".repeat(32) + "\r\nHeader: bad"));
    }
}
