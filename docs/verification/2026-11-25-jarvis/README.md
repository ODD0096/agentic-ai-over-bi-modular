# 2026-11-25-jarvis

Screens before and after the change, at 1440, 1280 and 390 px. `compare/` shows before, after, and the
after image with every changed pixel in red.

| Screen | Changed | Compare |
|---|---|---|
| dashboards-fpa-performance-1280x760.png | 0.1% | [compare/dashboards-fpa-performance-1280x760.png](compare/dashboards-fpa-performance-1280x760.png) |
| dashboards-fpa-performance-1440x900.png | 0.1% | [compare/dashboards-fpa-performance-1440x900.png](compare/dashboards-fpa-performance-1440x900.png) |
| dashboards-fpa-performance-390x844.png | 1.3% | [compare/dashboards-fpa-performance-390x844.png](compare/dashboards-fpa-performance-390x844.png) |
| home-1280x760.png | 0.8% | [compare/home-1280x760.png](compare/home-1280x760.png) |
| home-1440x900.png | 0.5% | [compare/home-1440x900.png](compare/home-1440x900.png) |
| home-390x844.png | 1.3% | [compare/home-390x844.png](compare/home-390x844.png) |

Jarvis fits beside the account menu at all three widths. The mobile wordmark is smaller to keep both controls in view. The open panel stays within the viewport and leaves the main navigation accessible. See the [desktop](open/home-1440x900.png), [laptop](open/home-1280x760.png), and [phone](open/home-390x844.png) captures.

The comparison includes the Next.js development indicator and small differences in the timing of Home content. The demo catalog returned HTTP 500 before and after the change because the peer-company table is missing. The dashboard captures verify its header layout. The Playwright journey uses a fixture to verify navigation and scope changes on the populated dashboard surface.
