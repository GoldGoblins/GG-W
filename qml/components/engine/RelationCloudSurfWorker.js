// One shoreline per worker. Only the packed wave coefficients survive setup.
import {coastalModes} from './RelationCloudSurf.js';

self.onmessage=({data})=>{
    const modes=coastalModes(data);
    self.postMessage(modes,[modes.buffer]);
    self.close();
};
