import assert from 'node:assert/strict';
import test from 'node:test';

import { EXPIRED_FILE_MESSAGE, friendlyErrorMessage } from '../src/api.js';

test('maps unavailable server files to an actionable upload message', () => {
  assert.equal(
    friendlyErrorMessage('Source file not found or expired', 'Conversion failed'),
    EXPIRED_FILE_MESSAGE,
  );
  assert.equal(
    friendlyErrorMessage('File is no longer available.', 'Download failed'),
    EXPIRED_FILE_MESSAGE,
  );
});

test('preserves ordinary API error details', () => {
  assert.equal(
    friendlyErrorMessage('Unsupported conversion.', 'Conversion failed'),
    'Unsupported conversion.',
  );
  assert.equal(friendlyErrorMessage('', 'Conversion failed'), 'Conversion failed');
});
