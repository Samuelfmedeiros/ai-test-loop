import { test, expect } from '@playwright/test';

test.describe('AI Test Loop Smoke Tests', () => {
  test('@smoke project structure validation', async () => {
    const fs = require('fs');
    const path = require('path');
    
    const packageJson = JSON.parse(fs.readFileSync('package.json', 'utf8'));
    expect(packageJson).toHaveProperty('name');
    expect(packageJson.name).toContain('ai-test-loop');
  });

  test('@smoke test script exists', async () => {
    const fs = require('fs');
    const exists = fs.existsSync('scripts/selftest.js');
    expect(exists).toBeTruthy();
  });

  test('@smoke test runner works', async ({}) => {
    const { execSync } = require('child_process');
    const result = execSync('npm test', { encoding: 'utf8' });
    expect(result).toContain('PASS');
  });
});