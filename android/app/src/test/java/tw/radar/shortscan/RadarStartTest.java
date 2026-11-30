package tw.radar.shortscan;
import org.junit.Test;import static org.junit.Assert.*;
public class RadarStartTest {
 @Test public void requireEndpointAndToken(){assertFalse(RadarService.validEndpoint("", ""));assertFalse(RadarService.validEndpoint("wss://", "x"));assertFalse(RadarService.validEndpoint("ws://example.org/ws", "x"));assertFalse(RadarService.validEndpoint("wss://example.org/ws",""));assertTrue(RadarService.validEndpoint("wss://example.org/ws","x"));}
}