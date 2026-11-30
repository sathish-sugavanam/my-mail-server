// Cloudflare Email Worker: save each incoming message to R2.
// Bindings:  MAIL_BUCKET (R2 bucket), FALLBACK_ADDRESS (secret, verified destination)
// Test only: TEST_FAIL = "save" or "all". Remove it for normal use.

export default {
  // Mail never uses this. It gives web requests a plain 404 instead of an error.
  async fetch() {
    return new Response("Not found", { status: 404 });
  },

  async email(message, env) {
    try {
      await save(message, env);
    } catch (saveError) {
      console.error("Save failed, forwarding instead:", String(saveError));
      // If this also fails, the error is thrown on purpose. Never call setReject().
      if (env.TEST_FAIL === "all") throw new Error("TEST_FAIL=all");
      await message.forward(env.FALLBACK_ADDRESS);
      console.log("Forwarded to fallback address");
    }
  },
};

async function save(message, env) {
  if (env.TEST_FAIL) throw new Error(`TEST_FAIL=${env.TEST_FAIL}`);

  const raw = await new Response(message.raw).arrayBuffer();
  if (raw.byteLength !== message.rawSize) {
    throw new Error(`Read ${raw.byteLength} of ${message.rawSize} bytes`);
  }

  // Sorts by arrival time; the UUID keeps it unique.
  const time = new Date().toISOString().replace(/[:.]/g, "-");
  const key = `inbox/${time}-${crypto.randomUUID()}.eml`;

  const saved = await env.MAIL_BUCKET.put(key, raw, {
    httpMetadata: { contentType: "message/rfc822" },
    // Encoded so unusual characters survive. The sender is empty for bounces.
    customMetadata: {
      sender: encodeURIComponent(message.from ?? ""),
      recipient: encodeURIComponent(message.to),
    },
  });
  if (!saved) throw new Error("R2 did not confirm the save");
  console.log("Saved", key, raw.byteLength);
}
