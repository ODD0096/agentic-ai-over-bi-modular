// The app's content security policy has no 'unsafe-eval' (roadmap spec 0.2). Zod probes for it with
// `Function("")` the first time it parses, which the browser reports as a policy violation; jitless skips the
// probe (Zod then parses without generated code, as it would after a failed probe). The setting lives on
// globalThis, so this one call covers every copy of Zod in the bundle.
import { config } from 'zod';

config({ jitless: true });
