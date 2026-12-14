/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import { ThemeProvider } from './theme/ThemeContext';
import { AuthProvider } from './state/auth/AuthContext';
import { OrganizationProvider } from './state/organization/OrganizationContext';
import { AppShell } from './app/AppShell';

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <OrganizationProvider>
          <AppShell />
        </OrganizationProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
