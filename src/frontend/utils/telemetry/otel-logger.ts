// Copyright The OpenTelemetry Authors
// SPDX-License-Identifier: Apache-2.0

import { context, trace, Span } from '@opentelemetry/api';
import { logs, SeverityNumber } from '@opentelemetry/api-logs';
import { LoggerProvider, BatchLogRecordProcessor } from '@opentelemetry/sdk-logs';
import { OTLPLogExporter } from '@opentelemetry/exporter-logs-otlp-http';
import { resourceFromAttributes } from '@opentelemetry/resources';

let inited = false;

export function initOtelLogger() {
  if (inited) return;
  inited = true;

  const serviceName = process.env.OTEL_SERVICE_NAME || 'frontend';
  const url =
    process.env.OTEL_EXPORTER_OTLP_LOGS_ENDPOINT || 'http://otel-collector:4318/v1/logs';

  const provider = new LoggerProvider({
    resource: resourceFromAttributes({
      'service.name': serviceName,
    }),
    processors: [
      new BatchLogRecordProcessor(
        new OTLPLogExporter({
          url,
        })
      ),
    ],
  });

  logs.setGlobalLoggerProvider(provider);
}

export function otelLog(
  message: string,
  level: 'INFO' | 'WARN' | 'ERROR' = 'INFO',
  attrs: Record<string, unknown> = {},
  span?: Span
) {
  const logger = logs.getLogger(process.env.OTEL_SERVICE_NAME || 'frontend');

  const baseCtx = context.active();
  const ctx = span ? trace.setSpan(baseCtx, span) : baseCtx;

  const activeSpan = span || trace.getSpan(ctx);
  const sc = activeSpan?.spanContext();

  logger.emit({
    body: message,
    severityText: level,
    severityNumber:
      level === 'ERROR'
        ? SeverityNumber.ERROR
        : level === 'WARN'
        ? SeverityNumber.WARN
        : SeverityNumber.INFO,
    attributes: {
      ...attrs,
      ...(sc ? { trace_id: sc.traceId, span_id: sc.spanId } : {}),
    },
    context: ctx,
  });
}
