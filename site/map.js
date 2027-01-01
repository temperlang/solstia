// @ts-check
// The map: Natural Earth's time zone bands and coastlines, and a dot for
// each tz zone's main city, on an equirectangular projection from 84°N to
// 60°S. It draws, and finds what's near a point; app.js says what the
// zones there are, with Solstia.

/**
 * The map's data, as scripts/mapdata.py packs it: each band's nominal
 * offset in hours, its place names, and its rings; the coastlines; and
 * each zone's city, its latitude and longitude in 1/scale degrees.
 *
 * @typedef {{ scale: number, bands: { zone: number, places: string, rings: number[][] }[], coasts: number[][], cities: [string, number, number][] }} Packed
 */

/** @typedef {{ id: string, lat: number, lon: number }} City */

const NORTH = 84;
const SOUTH = -60;

/**
 * A packed line as longitude and latitude pairs, in degrees: its first
 * pair as is and each next a difference.
 *
 * @param {number[]} line
 * @param {number} scale
 * @returns {[number, number][]}
 */
function unpack(line, scale) {
  /** @type {[number, number][]} */
  const out = [];
  let lon = 0;
  let lat = 0;
  for (let i = 0; i < line.length; i += 2) {
    lon += line[i];
    lat += line[i + 1];
    out.push([lon / scale, lat / scale]);
  }
  return out;
}

/**
 * Whether a point is inside a ring, by crossings.
 *
 * @param {[number, number][]} ring
 * @param {number} lon
 * @param {number} lat
 */
function crosses(ring, lon, lat) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [x1, y1] = ring[j];
    const [x2, y2] = ring[i];
    if (y1 > lat !== y2 > lat && lon < x1 + ((lat - y1) * (x2 - x1)) / (y2 - y1)) inside = !inside;
  }
  return inside;
}

/**
 * The angle between two points, in radians, on a sphere: enough to rank
 * cities by nearness.
 *
 * @param {number} lat1
 * @param {number} lon1
 * @param {number} lat2
 * @param {number} lon2
 */
export function angle(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180;
  const h = Math.sin(((lat2 - lat1) * r) / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(((lon2 - lon1) * r) / 2) ** 2;
  return 2 * Math.asin(Math.min(1, Math.sqrt(h)));
}

export class ZoneMap {
  /**
   * @param {HTMLCanvasElement} canvas
   * @param {Packed} packed
   */
  constructor(canvas, packed) {
    this.canvas = canvas;
    this.bands = packed.bands.map((band) => ({
      zone: band.zone,
      places: band.places,
      rings: band.rings.map((ring) => unpack(ring, packed.scale)),
    }));
    this.coasts = packed.coasts.map((line) => unpack(line, packed.scale));
    /** @type {City[]} */
    this.cities = packed.cities.map(([id, lat, lon]) => ({ id, lat: lat / packed.scale, lon: lon / packed.scale }));
    /** The picked point, or null. @type {{ lat: number, lon: number } | null} */
    this.pick = null;
    /** The ids to mark. @type {Set<string>} */
    this.marked = new Set();
  }

  /** The band at a point, or -1: the last drawn, where bands overlap. */
  bandAt(/** @type {number} */ lon, /** @type {number} */ lat) {
    for (let k = this.bands.length - 1; k >= 0; k--) {
      let inside = false;
      for (const ring of this.bands[k].rings) if (crosses(ring, lon, lat)) inside = !inside;
      if (inside) return k;
    }
    return -1;
  }

  /**
   * The zones whose cities are nearest a point, nearest first.
   *
   * @param {number} lat
   * @param {number} lon
   * @param {number} count
   */
  nearest(lat, lon, count) {
    return this.cities
      .map((city) => ({ city, angle: angle(lat, lon, city.lat, city.lon) }))
      .sort((a, b) => a.angle - b.angle)
      .slice(0, count);
  }

  /** A point on the canvas, in CSS pixels, as longitude and latitude. */
  at(/** @type {number} */ x, /** @type {number} */ y) {
    const { width, height } = this.canvas.getBoundingClientRect();
    return { lon: (x / width) * 360 - 180, lat: NORTH - (y / height) * (NORTH - SOUTH) };
  }

  draw() {
    const canvas = this.canvas;
    const style = getComputedStyle(canvas);
    /** @param {string} name */
    const color = (name) => style.getPropertyValue(name).trim();
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext("2d"));
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const x = (/** @type {number} */ lon) => ((lon + 180) / 360) * width;
    const y = (/** @type {number} */ lat) => ((NORTH - lat) / (NORTH - SOUTH)) * height;
    ctx.fillStyle = color("--map-sea");
    ctx.fillRect(0, 0, width, height);
    const picked = this.pick ? this.bandAt(this.pick.lon, this.pick.lat) : -1;
    // Bands in three tints: whole hours alternate, and the rest stand out.
    this.bands.forEach((band, k) => {
      const whole = Number.isInteger(band.zone);
      ctx.fillStyle =
        k === picked ? color("--map-picked") : !whole ? color("--map-band-odd") : Math.abs(band.zone) % 2 ? color("--map-band-b") : color("--map-band-a");
      ctx.beginPath();
      for (const ring of band.rings) {
        ring.forEach(([lon, lat], i) => (i ? ctx.lineTo(x(lon), y(lat)) : ctx.moveTo(x(lon), y(lat))));
        ctx.closePath();
      }
      ctx.fill("evenodd");
      ctx.strokeStyle = color("--map-border");
      ctx.lineWidth = 0.5;
      ctx.stroke();
    });
    ctx.strokeStyle = color("--map-coast");
    ctx.lineWidth = 0.8;
    for (const line of this.coasts) {
      ctx.beginPath();
      line.forEach(([lon, lat], i) => (i ? ctx.lineTo(x(lon), y(lat)) : ctx.moveTo(x(lon), y(lat))));
      ctx.stroke();
    }
    for (const city of this.cities) {
      const on = this.marked.has(city.id);
      ctx.fillStyle = on ? color("--map-marked") : color("--map-city");
      ctx.beginPath();
      ctx.arc(x(city.lon), y(city.lat), on ? 3.5 : 1.5, 0, 2 * Math.PI);
      ctx.fill();
    }
    if (this.pick) {
      const px = x(this.pick.lon);
      const py = y(this.pick.lat);
      ctx.strokeStyle = color("--map-pick");
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(px, py, 6, 0, 2 * Math.PI);
      ctx.moveTo(px - 10, py);
      ctx.lineTo(px - 3, py);
      ctx.moveTo(px + 3, py);
      ctx.lineTo(px + 10, py);
      ctx.stroke();
    }
  }
}
