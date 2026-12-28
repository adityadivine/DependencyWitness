import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import schema from '../../../packages/contracts/schemas/investigation-v1.json';

const ajv = new Ajv2020({ allErrors: true, strict: true });
addFormats(ajv);
export const validateInvestigation = ajv.compile(schema);
