import "@testing-library/jest-dom/vitest";
import { vi } from 'vitest';

vi.mock('../categoryRequest', () => ({ categoryRequest: async () =>
  ['IT Support', 'Infrastructure and Systems', 'Networking', 'Cloud', 'Cybersecurity', 'Other'].map((name, id) => ({ id, name, is_builtin: true, status: 'active', sort_order: id, job_count: 0, cv_count: 0 }))
}));

// jsdom has no native modal lifecycle. Browser checks cover the actual top layer.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
}
