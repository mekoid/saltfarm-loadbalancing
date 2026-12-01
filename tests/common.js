import http from 'k6/http';
import exec from 'k6/execution';
import { check } from 'k6';
import { Counter } from 'k6/metrics';

const perBackend = new Counter('backend_responses');
const rate = Number(__ENV.RPS || __ENV.RATE || 1);
const vus = Number(__ENV.VUS || 64);
const maxVus = Number(__ENV.MAX_VUS || vus);
const baseUrl = (__ENV.BASE_URL || 'http://tambakgaram.tripens').replace(/\/+$/, '');
export const options = {
  scenarios: {
    workload: {
      executor: 'constant-arrival-rate',
      rate, timeUnit: '1s', duration: __ENV.DURATION || '30s',
      preAllocatedVUs: vus, maxVUs: maxVus, gracefulStop: '35s',
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'min', 'max', 'count'],
  thresholds: __ENV.ENFORCE_THRESHOLDS === '1' ? { checks: ['rate>=0.99'], http_req_failed: ['rate<=0.01'] } : {},
};
export function request(variable, allHeavy = false) {
  const slot = exec.scenario.iterationInTest % 10;
  const level = allHeavy ? 'heavy' : variable ? (slot < 5 ? 'light' : slot < 8 ? 'medium' : 'heavy') : 'medium';
  const response = http.get(baseUrl + '/api/workload/' + level, {
    tags: { level }, timeout: '32s',
  });
  const hostname = response.headers['X-Backend-Hostname'];
  perBackend.add(1, { backend: hostname || 'unattributed', level });
  check(response, {
    'HTTP 200 with backend identity': r => r.status === 200 && Boolean(hostname),
  });
}
