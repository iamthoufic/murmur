// Passes raw microphone samples to the page. Nothing is compressed, which training needs.
registerProcessor("tap", class extends AudioWorkletProcessor {
  process([input]) { if (input[0]) this.port.postMessage(input[0].slice()); return true; }
});
