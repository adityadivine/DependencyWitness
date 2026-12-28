import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import schema from '../../../packages/contracts/schemas/investigation-v1.json';

const ajv = new Ajv2020({ allErrors: true, strict: true });
addFormats(ajv);
export const validateInvestigation = ajv.compile(schema);

export function checkEvidenceReferences(data: { evidence: { id: string }[]; findings: { id: string; evidenceIds: string[] }[] }): string[] {
  const errors: string[] = [];
  const ids = new Set<string>();
  for (const item of data.evidence) {
    if (ids.has(item.id)) errors.push('Duplicate evidence ID: ' + item.id);
    ids.add(item.id);
  }
  const findings = new Set<string>();
  for (const finding of data.findings) {
    if (findings.has(finding.id)) errors.push('Duplicate finding ID: ' + finding.id);
    findings.add(finding.id);
    for (const id of finding.evidenceIds) {
      if (!ids.has(id)) errors.push('Unknown evidence ID: ' + id);
    }
  }
  return errors;
}
