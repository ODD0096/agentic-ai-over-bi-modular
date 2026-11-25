// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { Suspense } from 'react';
import { FrontierLogo } from '@/components/brand/FrontierLogo';
import { LoginLoading } from '@/features/authentication/components/LoginLoading';
import { LoginForm } from '@/features/authentication/components/LoginForm';

const LoginPage = () => (
	<div className="ff-login">
		<div className="ff-login-card">
			<FrontierLogo size={50} />
			<div className="ff-login-head">
				<h1>Welcome back</h1>
				<p>Sign in to your organisation&apos;s workspace.</p>
			</div>
			<Suspense fallback={<LoginLoading />}>
				<LoginForm />
			</Suspense>
		</div>
		<p className="ff-login-foot">Every figure traced to its source.</p>
	</div>
);

export default LoginPage;
