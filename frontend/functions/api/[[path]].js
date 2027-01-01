// Cloudflare Pages Function: forwards every /api/* request to the Paalam API on AWS.
// The app keeps calling /api on its own domain (paalam.pages.dev), so no CORS setup is
// needed and the service worker already leaves /api alone.
//
// API_ORIGIN is set in the Pages project settings, for example
// https://d1234abcd.cloudfront.net (the SiteUrl output of the "paalam" CloudFormation stack).
export async function onRequest({ request, env }) {
  if (!env.API_ORIGIN) {
    return Response.json(
      { success: false, data: null, error: { code: "not_configured", message: "API_ORIGIN is not set." } },
      { status: 503 },
    );
  }
  const incoming = new URL(request.url);
  const target = new URL(incoming.pathname + incoming.search, env.API_ORIGIN);
  // Same method, headers and (streamed) body; the Host header follows the new URL.
  return fetch(new Request(target, request));
}
