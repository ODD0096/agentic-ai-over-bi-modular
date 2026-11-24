import { test, expect } from "@playwright/test";

/* The fit dashboards (Executive Overview V5, D2 Performance & Variance) (owner, 18 Nov 2026): the header and KPI row as they were; below them an invisible 12-column
   grid that fills the screen. At every desktop size the page never scrolls and no tile cuts off its content. */

test.use({ storageState: { cookies: [], origins: [] } });

for (const [dash, tiles] of [
  ["fpa-executive", 8],
  ["fpa-performance", 6],
  // D3 as the owner's photos (19 Nov 2026): forecasts by metric, then the trajectory, the revision bridge and model health
  ["fpa-forecast", 4],
] as const)
  for (const [w, h] of [
    [1920, 1080],
    [1600, 900],
    [1440, 900],
    [1366, 768],
  ] as const)
    test(`${dash} fits ${w}×${h} without scrolling or clipping`, async ({
      page,
    }) => {
      await page.goto("/login");
      const s = await page.evaluate(
        async () =>
          (
            await fetch("/api/dev-login", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ key: "cvn_cfo" }),
            })
          ).status,
      );
      expect(s).toBe(200);
      await page.setViewportSize({ width: w, height: h });
      await page.goto(`/dashboards/${dash}`);
      await expect(page.locator('[class*="fitCard"]').first()).toBeVisible({
        timeout: 60_000,
      });
      await page.waitForLoadState("networkidle");
      await expect(page.locator('[class*="fitCard"]')).toHaveCount(tiles);
      const r = await page.evaluate(() => ({
        pageScroll: document.scrollingElement!.scrollHeight > innerHeight,
        clipped: [...document.querySelectorAll('[class*="fitCard"]')]
          .filter((e) => {
            const b = e.querySelector('[class*="cardBody"]')!;
            // a body that scrolls inside itself on purpose (a deep tree) is not clipped
            if (getComputedStyle(b).overflowY === "auto") return false;
            return b.scrollHeight > b.clientHeight + 2;
          })
          .map((e) => e.getAttribute("aria-label")),
      }));
      // every tile is read: no tile shows an error
      await expect(
        page.locator('[class*="fitCard"] [class*="error"]'),
      ).toHaveCount(0);
      expect(r.pageScroll).toBe(false);
      expect(r.clipped).toEqual([]);
    });
