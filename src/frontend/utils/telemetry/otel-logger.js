// Copyright The OpenTelemetry Authors
// SPDX-License-Identifier: Apache-2.0

const { context, trace } = require('@opentelemetry/api');
const { logs, SeverityNumber } = require('@opentelemetry/api-logs');
const { LoggerProvider, BatchLogRecordProcessor } = require('@opentelemetry/sdk-logs');
const { OTLPLogExporter } = require('@opentelemetry/exporter-logs-otlp-http');
const { Resource } = require('@opentelemetry/resources');
const { SemanticResourceAttributes } = require('@opentelemetry/semantic-conventions');

let inited = false;
let logger;

function initOtelLogger() {
  if (inited) return;
  inited = true;

  const serviceName = process.env.OTEL_SERVICE_NAME || 'frontend';
  const base = process.env.OTEL_EXPORTER_OTLP_ENDPOINT || 'http://otel-collector:4318';
  const url = process.env.OTEL_EXPORTER_OTLP_LOGS_ENDPOINT || `${base.replace(/\/$/, '')}/v1/logs`;

  const provider = new LoggerProvider({
    resource: new Resource({
      [SemanticResourceAttributes.SERVICE_NAME]: serviceName,
    }),
  });

  provider.addLogRecordProcessor(
    new BatchLogRecordProcessor(new OTLPLogExporter({ url }))
  );

  logs.setGlobalLoggerProvider(provider);
  logger = logs.getLogger(serviceName);
}

function otelLog(message, level = 'INFO', attrs = {}) {
  if (!logger) logger = logs.getLogger(process.env.OTEL_SERVICE_NAME || 'frontend');

  const span = trace.getSpan(context.active());
  const sc = span ? span.spanContext() : null;

  const sev =
    level === 'ERROR' ? SeverityNumber.ERROR :
    level === 'WARN'  ? SeverityNumber.WARN  :
                        SeverityNumber.INFO;

  logger.emit({
    body: message,
    severityText: level,
    severityNumber: sev,

    attributes: {
      ...attrs,
      ...(sc ? { trace_id: sc.traceId, span_id: sc.spanId } : {}),
    },

    context: context.active(),
  });
}

module.exports = { initOtelLogger, otelLog };
