#!/usr/bin/env node
'use strict';
// Maintainer build: regenerate the chat bundle. `npm test` fails if it is stale.
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
execFileSync(process.execPath, [path.join(ROOT, 'cli', 'claim-auditor.js'), 'chat', '--out', path.join(ROOT, 'chat')], { stdio: 'inherit' });
