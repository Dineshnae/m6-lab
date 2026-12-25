// Every switch and fixed display limit of the page, in one place. Limits that belong to the method are data and
// come from `rules` in data/report.json.

// THE data switch. false: the real files in data/. true: the synthetic stand-in in dev_data/.
const USE_STAND_IN = false;

// For tests: "?data=dev" or "?data=real" overrides the switch, "?report=dev" loads the sample report and "?flow=dev"
// the invented flow layers. Whatever is invented is named in the yellow bar, and the badge in the navigation says "invented data".
const query = new URLSearchParams(globalThis.location?.search ?? '');
const dev = (key, otherwise) => (query.has(key) ? query.get(key) === 'dev' : otherwise);
const standIn = dev('data', USE_STAND_IN), sampleReport = dev('report', false), standInFlow = dev('flow', standIn);

export const CONFIG = {
  useStandIn: USE_STAND_IN, // the release test looks at this one
  standIn, sampleReport, standInFlow,
  dataDir: standIn ? 'dev_data/' : 'data/',
  modelModule: standIn ? '../dev_data/model_stub.js' : './model.js',
  reportUrl: sampleReport ? 'dev_data/report_sample.json' : 'data/report.json',
  flowDir: standInFlow ? 'dev_data/flow/' : 'data/flow/',

  range: { mach: [0.68, 0.94], alpha: [-0.5, 6.5] }, // of the sliders and the map; the training range lies inside
  start: { mach: 0.8395, alpha: 3.06 }, // AR-138 test 2308
  startLayers: ['sonic'], // flow layers that are on at first, if a real CFD solution at the start condition exists
  snap: { mach: 5e-4, alpha: 5e-3 }, // a condition this close to a stored one is moved onto it
  digits: { mach: 4, alpha: 2 },
  keys: { mach: [0.005, 0.001], alpha: [0.1, 0.01] }, // arrow-key steps, the second with Shift; both leave the snap range

  // Colour limits are the same at every condition. The scale of the uncertainty is set once, from the model.
  limits: { cp: [-1.6, 1.6], diff: [-0.1, 0.1] },
  cpAxis: { min: -1.5, max: 1.0 }, // of the plots against x/c, widened in steps of 0.5 if the data need it
  band: 0.9, // share of the surface that every band of the surrogate is meant to hold; see bandOf in physics.js
  loadSd: 2, // half-width of the intervals of the loads, in standard deviations
};
