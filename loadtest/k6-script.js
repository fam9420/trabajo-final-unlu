// Load test del detector de spikes. Corre contra el Service del modelo.
//   k6 run -e MODEL_URL=http://localhost:8081 -e SLEEP=0.05 loadtest/k6-script.js
// En el cluster: loadtest/k6-job.yaml (la carga pega al Service y se reparte
// entre todas las réplicas que agregue el HPA).
import http from "k6/http";
import { check, sleep } from "k6";

const SLEEP = Number(__ENV.SLEEP || 0.05);
const PEAK_VUS = Number(__ENV.PEAK_VUS || 30);
const VUS = Number(__ENV.VUS || 0);
const DURATION = __ENV.DURATION || "60s";
const MODEL_URL = __ENV.MODEL_URL || "http://localhost:8081";

export const options = {
  scenarios: VUS > 0
    ? { constant: { executor: "constant-vus", vus: VUS, duration: DURATION } }
    : {
        ramp: {
          executor: "ramping-vus",
          startVUs: 1,
          stages: [
            { duration: "30s", target: Math.max(1, Math.round(PEAK_VUS / 3)) },
            { duration: "1m", target: PEAK_VUS },
            { duration: "30s", target: 0 },
          ],
        },
      },
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<2000"],
  },
};

export default function () {
  const payload = JSON.stringify({
    spikes_ayer: 2,
    spikes_tarde_ayer: 1,
    spikes_7d: 6,
    cm_max_ayer_rel: 1.3,
    dem_prev_max: 18000,
    pico_ayer: 1,
  });
  const res = http.post(`${MODEL_URL}/predict`, payload, {
    headers: { "Content-Type": "application/json" },
  });
  check(res, { "predict 200": (r) => r.status === 200 });
  sleep(SLEEP);
}
