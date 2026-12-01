import http from 'k6/http';
import { check } from 'k6';
import { Counter } from 'k6/metrics';

const backendResponses = new Counter('statistics_backend_responses');
const baseUrl = (__ENV.BASE_URL || 'http://tambakgaram.tripens').replace(/\/+$/, '');

export const options = {
  scenarios: {
    statistics: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RPS || 100),
      timeUnit: '1s',
      duration: __ENV.DURATION || '60s',
      preAllocatedVUs: Number(__ENV.VUS || 100),
      maxVUs: Number(__ENV.MAX_VUS || 500),
      gracefulStop: '10s',
    },
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'min', 'max', 'count'],
};

export default function () {
  const res = http.get(`${baseUrl}/api/statistics`, {
    tags: { endpoint: 'statistics' },
    timeout: '32s',
  });
  const backend = res.headers['X-Backend-Hostname'] || 'unattributed';
  backendResponses.add(1, { backend });

  check(res, {
    'HTTP status 200': (r) => r.status === 200,
    'backend identity present': (r) => Boolean(r.headers['X-Backend-Hostname']),
  });
}
