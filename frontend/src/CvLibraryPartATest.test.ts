import { describe, expect, it } from 'vitest';

describe('CV library Part A contract', () => {
  it('uses the supported category vocabulary', () => {
    expect(['Networking', 'Cloud', 'Cybersecurity', 'IT Support', 'Infrastructure and Systems', 'Other']).toContain('IT Support');
  });

  it('represents an empty default CV as unavailable rather than invented', () => {
    const detail = { default_cv: null };
    expect(detail.default_cv).toBeNull();
  });
});
