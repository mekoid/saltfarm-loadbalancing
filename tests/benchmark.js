import { options, request } from './common.js';
export { options };
export default function () { request(__ENV.WORKLOAD === 'variable'); }
