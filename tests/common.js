import http from 'k6/http';
import exec from 'k6/execution';
import { check } from 'k6';
import { Counter } from 'k6/metrics';

const perBackend = new Counter('backend_responses');
const mismatches = new Counter('config_mismatches');
const rate = Number(__ENV.RPS || __ENV.RATE || 1);
const vus = Number(__ENV.VUS || 64);
const maxVus = Number(__ENV.MAX_VUS || vus);
const baseUrl = (__ENV.BASE_URL || 'http://tambakgaram.tripens').replace(/\/+$/, '');
const profile = __ENV.BENCHMARK_PROFILE || 'domain';
if (!['domain', 'pbkdf2'].includes(profile)) throw new Error('Invalid BENCHMARK_PROFILE');
const endpoint = profile === 'pbkdf2' ? '/api/benchmark/pbkdf2/' : '/api/workload/';
const requestTimeout = __ENV.REQUEST_TIMEOUT || '32s';
const gracefulStop = __ENV.GRACEFUL_STOP || '35s';
export const options = {
  discardResponseBodies: true,
  scenarios: {
    workload: {
      executor: 'constant-arrival-rate',
      rate, timeUnit: '1s', duration: __ENV.DURATION || '30s',
      preAllocatedVUs: vus, maxVUs: maxVus, gracefulStop,
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'min', 'max', 'count'],
  thresholds: __ENV.ENFORCE_THRESHOLDS === '1' ? { checks: ['rate>=0.99'], http_req_failed: ['rate<=0.01'] } : {},
};
export function request(variable, allHeavy = false) {
  const slot = exec.scenario.iterationInTest % 10;
  const level = allHeavy ? 'heavy' : variable ? (slot < 5 ? 'light' : slot < 8 ? 'medium' : 'heavy') : 'medium';
  const response = http.get(baseUrl + endpoint + level, {
    tags: { level }, timeout: requestTimeout,
  });
  const hostname = response.headers['X-Backend-Hostname'];
  perBackend.add(1, { backend: hostname || 'unattributed', level });
  const expected = (!__ENV.EXPECTED_ALGORITHM || response.headers['X-Lb-Algorithm'] === __ENV.EXPECTED_ALGORITHM)
    && (!__ENV.EXPECTED_BACKEND || hostname === __ENV.EXPECTED_BACKEND);
  const matches = response.status !== 200 || expected;
  if (!matches) mismatches.add(1);
  check(response, {
    'HTTP 200 with backend identity': r => r.status === 200 && Boolean(hostname),
    'Expected algorithm and backend': () => matches,
  });
}
