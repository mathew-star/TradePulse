type ApiDetail = {
  summary: string;
  description?: string;
};

export const withTag = (tag: string) => {
  return (detail: ApiDetail) => ({
    detail: {
      tags: [tag],
      ...detail,
    },
  });
};