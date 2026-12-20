// Create a tiny, seekable MP4 without a download, ffmpeg or a real cooking recording.
// Chrome WebCodecs encodes one timestamp-labelled keyframe per second.
export async function encodeFrames(seconds) {
  const canvas = document.createElement("canvas");
  canvas.width = 320;
  canvas.height = 180;
  const ctx = canvas.getContext("2d");
  const frames = [];
  let config;
  const settings = { codec: "avc1.42001e", width: 320, height: 180, bitrate: 100000,
    framerate: 1, avc: { format: "avc" }, hardwareAcceleration: "prefer-software" };
  const supported = await VideoEncoder.isConfigSupported(settings);
  if (!supported.supported) throw new Error("Chrome lacks AVC WebCodecs encoding");
  const encoder = new VideoEncoder({
    output(chunk, meta) {
      if (meta.decoderConfig?.description) config = [...new Uint8Array(meta.decoderConfig.description)];
      const bytes = new Uint8Array(chunk.byteLength);
      chunk.copyTo(bytes);
      frames.push([...bytes]);
    },
    error(error) { throw error; },
  });
  encoder.configure(settings);
  for (let sec = 0; sec < seconds; sec++) {
    ctx.fillStyle = sec % 2 ? "#60371c" : "#744828";
    ctx.fillRect(0, 0, 320, 180);
    ctx.fillStyle = "#fff4df";
    ctx.font = "bold 17px sans-serif";
    ctx.fillText("SYNTHETIC QA VIDEO", 22, 35);
    ctx.font = "bold 42px monospace";
    ctx.fillText(String(Math.floor(sec / 60)).padStart(2, "0") + ":" +
      String(sec % 60).padStart(2, "0"), 90, 105);
    ctx.font = "14px sans-serif";
    ctx.fillText("Local playback fixture", 75, 145);
    const frame = new VideoFrame(canvas, { timestamp: sec * 1000000, duration: 1000000 });
    encoder.encode(frame, { keyFrame: true });
    frame.close();
    if (encoder.encodeQueueSize > 8) await encoder.flush();
  }
  await encoder.flush();
  encoder.close();
  return { frames, config };
}

const bytes = (...values) => Buffer.concat(values.map(v => Buffer.isBuffer(v) ? v : Buffer.from(v)));
const u16 = n => { const b = Buffer.alloc(2); b.writeUInt16BE(n); return b; };
const u32 = n => { const b = Buffer.alloc(4); b.writeUInt32BE(n); return b; };
const box = (type, ...parts) => { const body = bytes(...parts); return bytes(u32(body.length + 8), type, body); };
const full = (type, flags, ...parts) => box(type, u32(flags), ...parts);
const matrix = bytes(...[65536,0,0,0,65536,0,0,0,1073741824].map(u32));

// One chunk of sequential AVC samples. All samples are sync samples.
export function makeMp4({ frames, config }) {
  const samples = frames.map(f => Buffer.from(f));
  const duration = samples.length * 1000;
  const ftyp = box("ftyp", "isom", u32(512), "isomiso2avc1mp41");
  const mdat = box("mdat", ...samples);
  const avc1 = box("avc1", Buffer.alloc(6), u16(1), Buffer.alloc(16), u16(320), u16(180),
    u32(0x480000), u32(0x480000), u32(0), u16(1), Buffer.alloc(32), u16(24), u16(65535),
    box("avcC", Buffer.from(config)));
  const stbl = box("stbl", full("stsd", 0, u32(1), avc1),
    full("stts", 0, u32(1), u32(samples.length), u32(1000)),
    full("stsc", 0, u32(1), u32(1), u32(samples.length), u32(1)),
    full("stsz", 0, u32(0), u32(samples.length), ...samples.map(s => u32(s.length))),
    full("stco", 0, u32(1), u32(ftyp.length + 8)));
  const minf = box("minf", full("vmhd", 1, Buffer.alloc(8)),
    box("dinf", full("dref", 0, u32(1), full("url ", 1))), stbl);
  const mdia = box("mdia", full("mdhd", 0, u32(0), u32(0), u32(1000), u32(duration), u16(0x55c4), u16(0)),
    full("hdlr", 0, u32(0), "vide", Buffer.alloc(12), "Video\0"), minf);
  const trak = box("trak", full("tkhd", 7, u32(0), u32(0), u32(1), u32(0), u32(duration),
    Buffer.alloc(16), matrix, u32(320 << 16), u32(180 << 16)), mdia);
  const moov = box("moov", full("mvhd", 0, u32(0), u32(0), u32(1000), u32(duration),
    u32(65536), u16(256), Buffer.alloc(10), matrix, Buffer.alloc(24), u32(2)), trak);
  return bytes(ftyp, mdat, moov);
}
