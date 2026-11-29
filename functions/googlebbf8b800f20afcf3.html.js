// Serve the verification file at Google's exact URL, including the .html extension.
export function onRequest() {
  return new Response("google-site-verification: googlebbf8b800f20afcf3.html", {
    headers: { "Content-Type": "text/plain; charset=utf-8" }
  });
}
