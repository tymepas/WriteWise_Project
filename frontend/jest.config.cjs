module.exports = {
  roots: ["<rootDir>/src"],
  testEnvironment: "jsdom",
  setupFilesAfterEnv: ["<rootDir>/src/setupTests.js"],
  resetMocks: true,
  transform: {
    "^.+\\.jsx?$": ["babel-jest", {
      presets: [
        ["@babel/preset-env", { targets: { node: "current" } }],
        ["@babel/preset-react", { runtime: "automatic" }],
      ],
    }],
  },
  moduleNameMapper: {
    "\\.(css|svg|png|jpe?g|gif|webp|woff2?)$": "<rootDir>/src/testing/assetMock.js",
    "^@/(.*)$": "<rootDir>/src/$1",
  },
};
