const POSTHOG_KEY = import.meta.env.VITE_POSTHOG_KEY

export async function startAnalytics(): Promise<void> {
  if (!POSTHOG_KEY) return
  const { default: posthog } = await import('posthog-js')
  posthog.init(POSTHOG_KEY, {
    api_host: 'https://eu.i.posthog.com',
    // Keep identifiers in memory only: no cookies or local storage.
    // Unlike cookieless mode, PostHog still receives the IP address,
    // so GeoIP can add country, region and city. The project setting
    // "Discard client IP data" removes the IP before events are stored.
    persistence: 'memory',
    disable_session_recording: true,
  })
}
