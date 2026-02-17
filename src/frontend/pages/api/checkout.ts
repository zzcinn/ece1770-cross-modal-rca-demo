// Copyright The OpenTelemetry Authors
// SPDX-License-Identifier: Apache-2.0

import type { NextApiRequest, NextApiResponse } from 'next';
import InstrumentationMiddleware from '../../utils/telemetry/InstrumentationMiddleware';
import CheckoutGateway from '../../gateways/rpc/Checkout.gateway';
import { Empty, PlaceOrderRequest } from '../../protos/demo';
import { IProductCheckoutItem, IProductCheckout } from '../../types/Cart';
import ProductCatalogService from '../../services/ProductCatalog.service';
import { trace, SpanStatusCode } from '@opentelemetry/api';
import { initOtelLogger, otelLog } from '../../utils/telemetry/otel-logger';

initOtelLogger();
const tracer = trace.getTracer('frontend');

type TResponse = IProductCheckout | Empty;

const handler = async ({ method, body, query }: NextApiRequest, res: NextApiResponse<TResponse>) => {
  switch (method) {
    case 'POST': {
      const { currencyCode = '' } = query;
      const orderData = body as PlaceOrderRequest;

      try {
        otelLog('checkout: received request', 'INFO', {
          route: '/api/checkout',
          currencyCode: String(currencyCode),
        });

        const result: any = await tracer.startActiveSpan('checkout.placeOrder', async (span) => {
          try {
            otelLog('checkout: placing order', 'INFO', { currencyCode: String(currencyCode) }, span);
            const r = await CheckoutGateway.placeOrder(orderData);
            span.setStatus({ code: SpanStatusCode.OK });
            return r;
          } catch (err: any) {
            span.recordException(err);
            span.setStatus({ code: SpanStatusCode.ERROR });
            otelLog(`checkout: placeOrder failed: ${err?.message || err}`, 'ERROR');
            throw err;
          } finally {
            span.end();
          }
        });

        const { order: { items = [], ...order } = {} } = result;

        const productList: IProductCheckoutItem[] = await Promise.all(
          (items as any[]).map(({ item, cost }: any) => {
            const productId = item?.productId ?? '';
            const quantity = item?.quantity ?? 0;

            return tracer.startActiveSpan('productCatalog.getProduct', async (span) => {
              try {
                span.setAttribute('productId', String(productId));
                span.setAttribute('currencyCode', String(currencyCode));

                otelLog('checkout: fetching product', 'INFO', {
                  productId,
                  quantity,
                  currencyCode: String(currencyCode),
                });

                const product = await ProductCatalogService.getProduct(productId, currencyCode as string);
                span.setStatus({ code: SpanStatusCode.OK });

                return {
                  cost,
                  item: {
                    productId,
                    quantity,
                    product,
                  },
                } as IProductCheckoutItem;
              } catch (err: any) {
                span.recordException(err);
                span.setStatus({ code: SpanStatusCode.ERROR });
                otelLog(`checkout: getProduct failed: ${err?.message || err}`, 'ERROR', { productId });
                throw err;
              } finally {
                span.end();
              }
            });
          })
        );

        otelLog('checkout: success', 'INFO', { itemsCount: productList.length });

        return res.status(200).json({ ...order, items: productList });
      } catch (err: any) {
        otelLog(`checkout: handler failed: ${err?.message || err}`, 'ERROR', { route: '/api/checkout' });
        return res.status(500).send('');
      }
    }

    default: {
      return res.status(405).send('');
    }
  }
};

export default InstrumentationMiddleware(handler);
